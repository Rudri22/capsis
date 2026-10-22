from django.urls import path

from . import upload_views, views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    # Task E adds: path("overview/", ...), path("export/", ...)
    path("upload/", upload_views.upload, name="upload"),
    path(
        "upload/templates/<str:kind>.<str:extension>", upload_views.template, name="upload_template"
    ),
]
