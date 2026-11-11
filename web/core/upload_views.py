import csv
import io
import secrets
import time

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.html import format_html
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from openpyxl import Workbook

from accounts.decorators import permission_needed

from .forms import UploadForm
from .import_history import confirm_import
from .imports import HEADERS, read_file, validate
from .models import Term

PREVIEW_KEY = "data_import_preview"
PREVIEW_SECONDS = 15 * 60


@permission_needed("core.upload_data")
@never_cache
@require_http_methods(["GET", "POST"])
def upload(request):
    selected = request.GET.get("term") or request.session.get("selected_term")
    context = {"form": UploadForm(initial={"term": selected}), "terms": Term.objects.all()}
    if request.method == "POST" and request.POST.get("action") == "confirm":
        preview = request.session.get(PREVIEW_KEY)
        if (
            not preview
            or time.time() - preview["created"] > PREVIEW_SECONDS
            or not secrets.compare_digest(preview["token"], request.POST.get("token", ""))
        ):
            context["error"] = "Preview expired or unavailable. Upload the file again."
            return render(request, "core/upload.html", context, status=400)
        term = Term.objects.filter(pk=preview["term_id"]).first()
        if term is None:
            context["error"] = "The selected term no longer exists. Upload the file again."
            return render(request, "core/upload.html", context, status=400)
        try:
            rows, count, entry = confirm_import(
                preview["source"], preview["kind"], term, request.user, preview["token"]
            )
        except (IntegrityError, ValidationError):
            context["error"] = "Data changed since preview. Nothing was saved; upload again."
        else:
            if count:
                request.session.pop(PREVIEW_KEY, None)
                messages.success(
                    request,
                    format_html(
                        "Imported {} {} into {}. Skipped {} repeat submissions. "
                        '<a href="{}">View import #{}</a>.',
                        count,
                        preview["kind"],
                        term,
                        entry.skipped_count,
                        entry.get_absolute_url(),
                        entry.pk,
                    ),
                )
                return redirect("core:upload")
            context.update(
                preview=preview,
                rows=rows,
                can_save=False,
                selected_term=term,
                error="Data changed or contains errors. Nothing was saved.",
            )
        return render(request, "core/upload.html", context, status=400)
    if request.method == "POST":
        # A failed new upload must not leave a previous preview ready to confirm.
        request.session.pop(PREVIEW_KEY, None)
        form = UploadForm(request.POST, request.FILES)
        context["form"] = form
        if form.is_valid():
            term, kind = form.cleaned_data["term"], form.cleaned_data["kind"]
            try:
                source = read_file(form.cleaned_data["file"], kind)
            except ValidationError as exc:
                form.add_error("file", exc)
            else:
                rows = validate(source, kind, term)
                can_save = not any(row["errors"] for row in rows)
                preview = {
                    "source": source,
                    "kind": kind,
                    "term_id": term.pk,
                    "token": secrets.token_urlsafe(24),
                    "created": time.time(),
                }
                if can_save:
                    request.session[PREVIEW_KEY] = preview
                context.update(
                    preview=preview,
                    rows=rows,
                    can_save=can_save,
                    selected_term=term,
                    import_count=sum(row["include"] for row in rows),
                )
    return render(request, "core/upload.html", context)


@permission_needed("core.upload_data")
@require_GET
def template(request, kind, extension):
    if kind not in HEADERS or extension not in ("csv", "xlsx"):
        raise Http404
    term_id = request.GET.get("term", "")
    term = Term.objects.filter(pk=term_id).first() if term_id.isdecimal() else None
    # All example values are synthetic. Selecting a term makes the two templates agree.
    code = term.code if term else "202620"
    sample = (
        [code, "EECE 430", "29901", "1", "MWF", "09:00", "09:50", "30", "35", "Demo Instructor"]
        if kind == "sections"
        else [
            "S-0000demo",
            "CCE",
            "E3",
            "EECE 430",
            "29901",
            "capacity",
            "no",
            "2026-10-22T09:00:00+03:00",
        ]
    )
    if extension == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        writer = csv.writer(response)
        writer.writerow(HEADERS[kind])
        writer.writerow(sample)
    else:
        book = Workbook()
        sheet = book.active
        sheet.title = kind
        sheet.append(HEADERS[kind])
        sheet.append(sample)
        sheet.freeze_panes = "A2"
        output = io.BytesIO()
        book.save(output)
        book.close()
        response = HttpResponse(
            output.getvalue(),
            content_type=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        )
    response["Content-Disposition"] = f'attachment; filename="{kind}-template.{extension}"'
    return response
