"""Login page redesign: the look changed, Django's login behaviour must not."""

import pytest
from django.urls import reverse

PASSWORD = "pass-1234-word"  # same as conftest._user


def test_login_page_is_standalone_and_uses_its_components(client, db):
    html = client.get(reverse("login")).content.decode()
    assert "Authorized departmental access only" not in html
    assert "Department access" in html
    assert '<p class="cl-capsis__wordmark">CAP-SIS</p>' in html
    assert "capsis-logo.png" not in html and "placement-lettering.png" not in html
    assert '<h1 class="cl-visually-hidden" id="cl-signin-title">Sign in</h1>' in html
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


def test_every_login_asset_exists(client, db):
    """Every static file the page links to exists, so a moved file fails here, not live."""
    import re

    from django.contrib.staticfiles import finders

    html = client.get(reverse("login")).content.decode()
    refs = re.findall(r'(?:href|src|data-src)="/static/([^"]+)"', html)
    paths = [p.split("?", 1)[0] for p in refs]
    assert paths and all(p.startswith("login_page/") for p in paths)
    missing = [p for p in paths if not finders.find(p)]
    assert not missing, missing
    for css in [p for p in paths if p.endswith(".css")]:
        folder = css.rsplit("/", 1)[0]
        text = open(finders.find(css), encoding="utf-8").read()
        for ref in re.findall(r'url\("(?!data:)([^"]+)"\)', text):
            assert finders.find(f"{folder}/{ref}"), f"{css} -> {ref}"


def test_campus_sequence_and_controls(client, db):
    import re

    html = client.get(reverse("login")).content.decode()
    scenes = re.findall(r'data-src="[^"]*/([^/"]+)"', html)
    assert scenes == [
        "aub-campus.jpg",
        "college-hall-arches.jpeg",
        "ivy-lawn.jpg",
        "college-hall-evening.jpg",
        "college-hall-night.jpg",
    ]
    assert 'aria-label="Choose a campus scene"' in html
    assert 'aria-label="Pause campus slideshow"' in html
    assert 'class="cl-campus__controls" hidden' in html
