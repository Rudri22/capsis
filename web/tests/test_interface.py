import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_invalid_upload_connects_errors_to_fields(client, admin_user, term):
    client.force_login(admin_user)
    response = client.post(reverse("core:upload"), {"term": term.pk, "kind": "sections"})
    html = response.content.decode()
    assert 'id="id_file_error"' in html
    assert 'aria-describedby="id_file_helptext id_file_error"' in html
    assert 'aria-invalid="true"' in html
    assert "This field is required." in html
    assert "Capacity Requests</a>" not in html


def test_login_error_retains_username_but_never_password(client):
    response = client.post(reverse("login"), {"username": "demo-user", "password": "wrong-secret"})
    html = response.content.decode()
    assert 'value="demo-user"' in html
    assert "wrong-secret" not in html
    assert 'aria-describedby="cl-auth-error"' in html


@pytest.mark.parametrize("route", ["core:home", "core:overview"])
def test_staff_empty_state_has_a_useful_next_step(client, staff_user, term, route):
    client.force_login(staff_user)
    html = client.get(reverse(route), {"term": term.pk}).content.decode()
    assert "Your administrator will load" in html
    assert "seed_demo" not in html
    assert 'href="/upload/"' not in html
    assert f'aria-current="page" href="/workflow/dashboard/?term={term.pk}">Dashboard</a>' in html
