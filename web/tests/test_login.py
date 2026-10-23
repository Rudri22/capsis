"""Login page redesign: the look changed, Django's login behaviour must not."""

import pytest
from django.urls import reverse

PASSWORD = "pass-1234-word"  # same as conftest._user


def test_login_page_is_standalone_and_uses_its_components(client, db):
    html = client.get(reverse("login")).content.decode()
    assert "Department Access" in html
    assert 'class="cl-page"' in html
    for part in ("cl-campus", "cl-university", "cl-capsis", "cl-auth"):
        assert part in html
    # Stand-alone: none of the shared app styles or navigation are loaded on this page.
    assert "bootstrap" not in html
    assert "css/capsis.css" not in html


def test_login_form_keeps_django_contract(client, db):
    html = client.get(reverse("login") + "?next=/review/").content.decode()
    assert 'name="csrfmiddlewaretoken"' in html
    assert 'name="username"' in html and 'autocomplete="username"' in html
    assert 'name="password"' in html and 'autocomplete="current-password"' in html
    assert 'name="next" value="/review/"' in html
    assert '<label class="cl-visually-hidden" for="id_username">Username</label>' in html
    assert 'aria-label="Show password"' in html


def test_wrong_password_shows_error_and_keeps_username(client, staff_user):
    response = client.post(reverse("login"), {"username": "staff1", "password": "wrong"})
    html = response.content.decode()
    assert response.status_code == 200
    assert "That username and password don't match" in html
    assert 'value="staff1"' in html
    assert 'aria-invalid="true"' in html


def test_empty_submission_asks_for_both_fields(client, db):
    html = client.post(reverse("login"), {}).content.decode()
    assert "Enter your username and password." in html


@pytest.mark.parametrize("next_url, expected", [("/review/", "/review/"), ("", "/")])
def test_valid_login_redirects_as_before(client, staff_user, next_url, expected):
    data = {"username": "staff1", "password": PASSWORD, "next": next_url}
    response = client.post(reverse("login"), data)
    assert response.status_code == 302
    assert response["Location"] == expected


def test_login_ignores_unsafe_next(client, staff_user):
    data = {"username": "staff1", "password": PASSWORD, "next": "https://evil.example/"}
    response = client.post(reverse("login"), data)
    assert response["Location"] == "/"


def test_other_pages_still_use_the_shared_layout(client, staff_user):
    client.force_login(staff_user)
    html = client.get(reverse("core:home")).content.decode()
    assert "bootstrap" in html and "cl-page" not in html
