from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from django.contrib import admin
from django.db import close_old_connections, connection
from django.urls import reverse

from core.import_history import ImportHistory, confirm_import
from core.imports import read_file, save_import
from core.models import Course, Request, Section
from core.upload_views import PREVIEW_KEY

from .test_uploads import REQUEST, SECTION, confirm, file, preview

pytestmark = pytest.mark.django_db


def test_confirm_receipt_links_to_summary_and_replay_does_not_duplicate(client, admin_user, term):
    client.force_login(admin_user)
    preview(client, term)
    token = client.session[PREVIEW_KEY]["token"]
    response = confirm(client)
    entry = ImportHistory.objects.get()
    assert (entry.actor, entry.term, entry.dataset_type) == (admin_user, term, "sections")
    assert (entry.imported_count, entry.skipped_count) == (1, 0)
    html = client.get(response.url).content.decode()
    assert entry.get_absolute_url() in html
    assert client.get(entry.get_absolute_url()).status_code == 200
    assert (
        client.post(reverse("core:upload"), {"action": "confirm", "token": token}).status_code
        == 400
    )
    assert ImportHistory.objects.count() == Section.objects.count() == 1


def test_repeat_submissions_are_counted_without_storing_rows(client, admin_user, term):
    save_import(read_file(file("sections", [SECTION]), "sections"), "sections", term)
    client.force_login(admin_user)
    later = REQUEST.copy()
    later[-1] = "2026-10-22T10:00:00+03:00"
    preview(client, term, "requests", [REQUEST, later])
    assert confirm(client).status_code == 302
    entry = ImportHistory.objects.get()
    assert (entry.imported_count, entry.skipped_count) == (1, 1)
    assert Request.objects.count() == 1
    assert set(entry.__dict__) == {
        "_state",
        "id",
        "actor_id",
        "term_id",
        "created_at",
        "dataset_type",
        "imported_count",
        "skipped_count",
        "confirmation_digest",
    }
    assert REQUEST[0] not in client.get(entry.get_absolute_url()).content.decode()


def test_invalid_preview_and_changed_data_create_no_history(client, admin_user, term):
    client.force_login(admin_user)
    bad = SECTION.copy()
    bad[5] = "bad time"
    preview(client, term, rows=[bad])
    assert PREVIEW_KEY not in client.session
    assert not ImportHistory.objects.exists()
    preview(client, term)
    save_import(read_file(file("sections", [SECTION]), "sections"), "sections", term)
    assert confirm(client).status_code == 400
    assert not ImportHistory.objects.exists()


def test_history_failure_rolls_back_imported_rows(admin_user, term):
    source = read_file(file("sections", [SECTION]), "sections")
    with patch(
        "core.import_history.ImportHistory.objects.create", side_effect=RuntimeError("fail")
    ):
        with pytest.raises(RuntimeError):
            confirm_import(source, "sections", term, admin_user, "synthetic-token")
    assert not Section.objects.exists()
    assert not Course.objects.exists()
    assert not ImportHistory.objects.exists()


def test_same_confirmation_service_token_returns_existing_receipt(admin_user, term):
    source = read_file(file("sections", [SECTION]), "sections")
    first = confirm_import(source, "sections", term, admin_user, "same-token")[2]
    second = confirm_import(source, "sections", term, admin_user, "same-token")[2]
    assert first.pk == second.pk
    assert ImportHistory.objects.count() == Section.objects.count() == 1


@pytest.mark.parametrize("method", ["get", "post"])
def test_staff_and_anonymous_cannot_access_history(client, staff_user, method):
    for url in (reverse("core:import_history"), reverse("core:import_history_detail", args=[1])):
        assert getattr(client, method)(url).status_code == 302
        client.force_login(staff_user)
        assert getattr(client, method)(url).status_code == 403
        client.logout()


def test_filters_pagination_empty_state_and_read_only_admin(client, admin_user, term):
    client.force_login(admin_user)
    url = reverse("core:import_history")
    assert "No successful imports" in client.get(url).content.decode()
    entries = [
        ImportHistory.objects.create(
            actor=admin_user,
            term=term,
            dataset_type="sections",
            imported_count=1,
            confirmation_digest=f"synthetic-{n}",
        )
        for n in range(26)
    ]
    response = client.get(url, {"term": term.pk, "kind": "sections"})
    assert response.context["page_obj"][0].pk == entries[-1].pk
    assert len(response.context["page_obj"]) == 25
    assert "kind=sections&amp;page=2" in response.content.decode()
    assert len(client.get(url, {"page": 2}).context["page_obj"]) == 1
    for filters in ({"kind": "requests"}, {"term": "bad"}, {"term": term.pk + 1}):
        assert not client.get(url, filters).context["page_obj"]
    model_admin = admin.site._registry[ImportHistory]
    for check in ("has_add_permission", "has_change_permission", "has_delete_permission"):
        assert not getattr(model_admin, check)(response.wsgi_request)
    assert client.post(url).status_code == 405


@pytest.mark.django_db(transaction=True)
def test_concurrent_confirmations_create_one_receipt(admin_user, term):
    if connection.vendor != "postgresql":
        pytest.skip("Row-lock concurrency is verified by PostgreSQL CI")
    source = read_file(file("sections", [SECTION]), "sections")

    def confirm_once():
        close_old_connections()
        try:
            return confirm_import(source, "sections", term, admin_user, "concurrent-token")[2].pk
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(lambda _: confirm_once(), range(2)))
    assert receipts[0] == receipts[1]
    assert ImportHistory.objects.count() == Section.objects.count() == 1
