from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.shortcuts import render
from django.urls import NoReverseMatch, reverse
from django.utils.cache import patch_vary_headers

from accounts.decorators import permission_needed
from core.models import Course, Request, Student, Suggestion
from engine.scoring import get_scorer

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
