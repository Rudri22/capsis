from django.urls import path

from . import import_history_views, reporting, upload_views

app_name = "core"

urlpatterns = [
    path("", reporting.overview, name="home"),
    path("overview/", reporting.overview, name="overview"),
    path("export/", reporting.export, name="export"),
    path("upload/", upload_views.upload, name="upload"),
    path("upload/history/", import_history_views.history, name="import_history"),
    path("upload/history/<int:pk>/", import_history_views.detail, name="import_history_detail"),
    path(
        "upload/templates/<str:kind>.<str:extension>", upload_views.template, name="upload_template"
    ),
]
