from django.urls import path

from . import import_history_views, upload_views, views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    # Task E adds: path("overview/", ...), path("export/", ...)
    path("upload/", upload_views.upload, name="upload"),
    path("upload/history/", import_history_views.history, name="import_history"),
    path("upload/history/<int:pk>/", import_history_views.detail, name="import_history_detail"),
    path(
        "upload/templates/<str:kind>.<str:extension>", upload_views.template, name="upload_template"
    ),
]
