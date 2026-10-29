from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from accounts.decorators import permission_needed

from .import_history import ImportHistory
from .models import Term


@permission_needed("core.upload_data")
@require_GET
def history(request):
    entries = ImportHistory.objects.select_related("actor", "term")
    term_id = request.GET.get("term", "")
    kind = request.GET.get("kind", "")
    if term_id:
        entries = entries.filter(term_id=term_id) if term_id.isdecimal() else entries.none()
    if kind:
        entries = entries.filter(dataset_type=kind)
    return render(
        request,
        "core/import_history.html",
        {
            "page_obj": Paginator(entries, 25).get_page(request.GET.get("page")),
            "terms": Term.objects.all(),
            "datasets": ImportHistory.Dataset.choices,
            "selected_term": term_id,
            "selected_kind": kind,
        },
    )


@permission_needed("core.upload_data")
@require_GET
def detail(request, pk):
    entry = get_object_or_404(ImportHistory.objects.select_related("actor", "term"), pk=pk)
    return render(request, "core/import_history_detail.html", {"entry": entry})
