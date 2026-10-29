from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

admin.site.site_header = "CAP-SIS administration"
admin.site.site_title = "CAP-SIS admin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("review/", include("review.urls")),
    path("engine/", include("engine.urls")),
    path("workflow/", include("workflow.urls")),
    path("", include("core.urls")),
]
