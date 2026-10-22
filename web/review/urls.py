from django.urls import path

from . import views

app_name = "review"

urlpatterns = [
    path("", views.queue, name="queue"),
    # Task G adds: path("<int:pk>/", views.detail, name="detail"),
    #              path("<int:pk>/decide/", views.decide, name="decide"),
]
