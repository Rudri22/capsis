from django.urls import path

from . import views

app_name = "engine"

urlpatterns = [
    path("generate/", views.generate, name="generate"),
    path("status/<uuid:job_id>/", views.status, name="status"),
]
