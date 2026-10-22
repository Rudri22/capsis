from django.contrib.auth.models import Group
from django.urls import reverse

from accounts.roles import ADMIN, STAFF
from engine.tasks import generate_suggestions


def test_roles_created_after_migrate(db):
    assert Group.objects.filter(name=STAFF).exists()
    assert Group.objects.filter(name=ADMIN).exists()


def test_staff_and_admin_permissions(staff_user, admin_user):
    assert staff_user.has_perm("core.decide_request")
    assert not staff_user.has_perm("core.upload_data")
    assert not staff_user.has_perm("core.generate_suggestions")
    assert admin_user.has_perm("core.upload_data")
    assert admin_user.has_perm("core.generate_suggestions")


def test_pages_require_login(client, db):
    for name in ("core:home", "review:queue"):
        response = client.get(reverse(name))
        assert response.status_code == 302
        assert reverse("login") in response["Location"]


def test_login_page_renders(client, db):
    assert client.get(reverse("login")).status_code == 200


def test_staff_sees_home_and_queue(client, staff_user, a_request):
    client.force_login(staff_user)
    assert client.get(reverse("core:home")).status_code == 200
    response = client.get(reverse("review:queue"))
    assert response.status_code == 200
    assert "S-0000demo" in response.content.decode()


def test_user_without_role_is_forbidden_from_queue(client, django_user_model):
    user = django_user_model.objects.create_user("norole", password="pass-1234-word")
    client.force_login(user)
    assert client.get(reverse("review:queue")).status_code == 403


def test_section_overlap(sections):
    mwf, tr = sections
    assert mwf.overlaps(tr) == 0
    assert mwf.overlaps(mwf) == 50 * 3
    assert mwf.room_slack == 5


def test_generate_suggestions_ranks_every_candidate(a_request):
    result = generate_suggestions.apply(args=[a_request.term_id]).get()
    a_request.refresh_from_db()
    assert result["done"] == 1
    assert a_request.status == "suggested"
    assert sorted(s.rank for s in a_request.suggestions.all()) == [1, 2]


def test_passwords_are_hashed_with_argon2(staff_user):
    assert staff_user.password.startswith("argon2")
