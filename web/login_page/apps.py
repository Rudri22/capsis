from django.apps import AppConfig


class LoginPageConfig(AppConfig):
    """The CAP-SIS sign-in page UI: templates and static files only, no models or views.

    Django's built-in LoginView renders `registration/login.html`, which this app provides.
    """

    name = "login_page"
    verbose_name = "CAP-SIS login page"
