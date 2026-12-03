from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils.cache import patch_vary_headers
from django.views.decorators.http import require_POST

from accounts.decorators import permission_needed
from core.models import Course, Decision, Request, Student, Suggestion
from engine.scoring import get_scorer

from .decisions import (
    OPEN_STATUSES,
    REASON_MAX,
    DecisionError,
    decide,
    default_option,
    options_for,
    top_option,
    week_preview,
)

PAGE_SIZE = 25

# Public sort key -> ORDER BY fields. "-key" sorts descending. Ties break on id for stable pages.
SORTS = {
    "submitted": ["submitted_at", "id"],
    "student": ["student__pseudonym", "id"],
    "course": ["course__code", "submitted_at", "id"],
    "status": ["status", "submitted_at", "id"],
}
DEFAULT_SORT = "submitted"

def _clean_filters(params):
    """Read the queue filters from GET, dropping blanks and values that are not valid choices."""
    filters = {}
    course = params.get("course", "").strip()
    if course and Course.objects.filter(code=course).exists():
        filters["course"] = course
    status = params.get("status", "").strip()
    if status in Request.Status.values:
        filters["status"] = status
    error_type = params.get("error_type", "").strip()
    if error_type in Request.ErrorType.values:
        filters["error_type"] = error_type
    class_code = params.get("class", "").strip()
    if class_code and Student.objects.filter(class_code=class_code).exists():
        filters["class"] = class_code
    query = params.get("q", "").strip()[:20]  # pseudonyms are at most 20 characters
    if query:
        filters["q"] = query
    return filters


def _clean_sort(value):
    key = (value or "").strip()
    return key if key.lstrip("-") in SORTS else DEFAULT_SORT


def _apply(queryset, filters, sort):
    if "course" in filters:
        queryset = queryset.filter(course__code=filters["course"])
    if "status" in filters:
        queryset = queryset.filter(status=filters["status"])
    if "error_type" in filters:
        queryset = queryset.filter(error_type=filters["error_type"])
    if "class" in filters:
        queryset = queryset.filter(student__class_code=filters["class"])
    if "q" in filters:
        queryset = queryset.filter(student__pseudonym__icontains=filters["q"])
    fields = SORTS[sort.lstrip("-")]
    if sort.startswith("-"):
        fields = [f"-{field}" for field in fields]
    return queryset.order_by(*fields)


def _sort_link(filters, current, key):
    """Query string for a column header: first click sorts ascending, a second click descending."""
    target = f"-{key}" if current == key else key
    params = dict(filters)
    if target != DEFAULT_SORT:
        params["sort"] = target
    return urlencode(params)


def _detail_url_pattern():
    """Row links go to the review screen (Task 7). Until that route exists, rows are not links."""
    try:
        return reverse("review:detail", args=[0]).replace("/0/", "/{pk}/")
    except NoReverseMatch:
        return None


@permission_needed("core.view_request")
def queue(request):
    """Review queue with HTMX filters, pseudonym search, sorting and pagination (SCRUM-23)."""
    filters = _clean_filters(request.GET)
    sort = _clean_sort(request.GET.get("sort"))

    requests = _apply(
        Request.objects.select_related("student", "course").prefetch_related(
            Prefetch(
                "suggestions",
                queryset=Suggestion.objects.filter(model_version=get_scorer().version)
                .select_related("section")
                .order_by("rank"),
                to_attr="ranked_suggestions",
            )
        ),
        filters,
        sort,
    )
    page = Paginator(requests, PAGE_SIZE).get_page(request.GET.get("page"))

    detail_pattern = _detail_url_pattern()
    for row in page:
        row.detail_url = detail_pattern.format(pk=row.pk) if detail_pattern else None

    sort_params = {} if sort == DEFAULT_SORT else {"sort": sort}
    page_params = {"page": page.number} if page.number > 1 else {}
    filter_qs = urlencode(filters)
    context = {
        "page": page,
        "filters": filters,
        "sort": sort,
        "sort_key": sort.lstrip("-"),
        "sort_desc": sort.startswith("-"),
        # Query strings the template appends to links, so filters survive sorting and paging.
        "filter_qs": filter_qs,
        "paging_qs": urlencode({**filters, **sort_params}),
        "courses": Course.objects.filter(requests__isnull=False).distinct().order_by("code"),
        "class_codes": Student.objects.order_by("class_code")
        .values_list("class_code", flat=True)
        .distinct(),
        "statuses": Request.Status.choices,
        "error_types": Request.ErrorType.choices,
        "has_filters": bool(filters),
        "sort_links": {key: _sort_link(filters, sort, key) for key in SORTS},
    }

    # A history-restore request (back button after the cache expired) needs the whole page.
    is_htmx = (
        request.headers.get("HX-Request") == "true"
        and request.headers.get("HX-History-Restore-Request") != "true"
    )
    context["is_htmx"] = is_htmx
    template = "review/partials/queue_results.html" if is_htmx else "review/queue.html"
    response = render(request, template, context)
    patch_vary_headers(response, ["HX-Request"])
    if is_htmx:
        # Keep the address bar in step with the filters so a view can be bookmarked or shared.
        query = urlencode({**filters, **sort_params, **page_params})
        response["HX-Push-Url"] = reverse("review:queue") + (f"?{query}" if query else "")
    return response


# --- request review screen (SCRUM-24) -------------------------------------------------------


def _is_htmx(request):
    return (
        request.headers.get("HX-Request") == "true"
        and request.headers.get("HX-History-Restore-Request") != "true"
    )


def _next_open(req):
    """The next undecided request in the same term, in queue order (oldest first)."""
    rows = Request.objects.filter(term_id=req.term_id, status__in=OPEN_STATUSES)
    if req.submitted_at is None:
        return rows.filter(submitted_at__isnull=True, pk__gt=req.pk).order_by("pk").first()
    following = rows.filter(
        Q(submitted_at__gt=req.submitted_at) | Q(submitted_at=req.submitted_at, pk__gt=req.pk)
    ).order_by("submitted_at", "pk").first()
    return following or rows.filter(submitted_at__isnull=True).order_by("pk").first()


def _detail_context(request, req, selected_id=None, error=None, reason=""):
    options = options_for(req)
    if selected_id is None and req.granted_section_id:
        selected_id = req.granted_section_id  # a decided request previews what was granted
    selected = next((o for o in options if str(o.section.pk) == str(selected_id)), None)
    selected = selected or default_option(req, options)
    top = top_option(options)
    is_open = req.status in OPEN_STATUSES
    return {
        "req": req,
        "options": options,
        "selected": selected,
        "top": top,
        "is_top": bool(top and selected and selected.section.pk == top.section.pk),
        "preview": week_preview(req, selected.section if selected else None),
        "decisions": req.decisions.select_related("actor", "section").order_by("-created_at"),
        "is_open": is_open,
        "can_decide": is_open and request.user.has_perm("core.decide_request"),
        "next_open": _next_open(req),
        "error": error,
        "reason": reason,
        "reason_max": REASON_MAX,
    }


def _get_request(pk):
    return get_object_or_404(
        Request.objects.select_related(
            "student", "course", "term", "requested_section", "granted_section"
        ),
        pk=pk,
    )


@permission_needed("core.view_request")
def detail(request, pk):
    """Request detail: student, ranked options, weekly preview and decision controls."""
    req = _get_request(pk)
    context = _detail_context(request, req, selected_id=request.GET.get("section"))
    if _is_htmx(request):
        # Choosing another section re-renders only the preview and the action buttons.
        response = render(request, "review/partials/decision_panel.html", context)
    else:
        response = render(request, "review/detail.html", context)
    patch_vary_headers(response, ["HX-Request"])
    return response


@permission_needed("core.decide_request")
@require_POST
def decide_view(request, pk):
    """Approve, revise or reject (POST only). Writes a Decision and updates the request status."""
    req = _get_request(pk)
    action = request.POST.get("action", "")
    section_id = request.POST.get("section")
    reason = request.POST.get("reason", "")
    try:
        decision = decide(req.pk, request.user, action, section_id, reason)
    except DecisionError as exc:
        req.refresh_from_db()
        context = _detail_context(request, req, section_id, error=str(exc), reason=reason)
        return render(request, "review/detail.html", context, status=400)

    label = {
        Decision.Action.APPROVE: "Approved",
        Decision.Action.REVISE: "Approved with a revised section",
        Decision.Action.REJECT: "Rejected",
    }[decision.action]
    where = f" (section {decision.section.number})" if decision.section else ""
    messages.success(request, f"{label}{where}. The decision is recorded in the audit log.")
    return redirect("review:detail", pk=req.pk)
