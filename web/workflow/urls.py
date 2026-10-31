from django.urls import path

from . import course_capacity, history, intake_editor, section_data, setup_views, views

app_name = "workflow"
urlpatterns = [
    path("forms/template/edit/", intake_editor.editor, name="form_template_editor"),
    path(
        "forms/templates/<int:pk>/preview/",
        intake_editor.template_preview,
        name="form_template_preview",
    ),
    path("semesters/<int:pk>/form/edit/", intake_editor.editor, name="form_editor"),
    path("semesters/<int:pk>/form/preview/", intake_editor.preview, name="form_preview"),
    path("semesters/new/", setup_views.create, name="semester_create"),
    path("semesters/<int:pk>/setup/", setup_views.workspace, name="semester_setup"),
    path("semesters/<int:pk>/templates/<str:kind>/", setup_views.template, name="setup_template"),
    path("semesters/<int:pk>/request/", setup_views.student_intake, name="student_intake"),
    path("history/requests/<int:pk>/", history.request_detail, name="history_request"),
    path("course-budget/", course_capacity.save_budget, name="course_budget"),
    path("section-data/", section_data.workspace, name="section_data"),
    path("section-data/template/<str:extension>/", section_data.template, name="section_template"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("requests/", views.requests_page, name="requests"),
    path("requests/<int:pk>/", views.request_detail, name="request"),
    path("students/<int:pk>/", views.student_profile, name="student"),
    path("solutions/", views.solutions, name="solutions"),
    path("action/", views.action, name="action"),
    path("decision/<int:pk>/", views.decision, name="decision"),
    path("approve/", views.bulk_approve, name="approve"),
    path("emails/", views.emails, name="emails"),
    path("emails/action/", views.email_action, name="email_action"),
    path("offers/<str:token>/", views.offer, name="offer"),
    path("tracking/", views.tracking, name="tracking"),
    path("enrollment/upload/", views.enrollment_upload, name="enrollment_upload"),
    path("enrollment/<int:pk>/", views.batch_detail, name="batch"),
    path("enrollment/<int:pk>/file/", views.batch_file, name="batch_file"),
    path("settings/", views.semester_settings, name="settings"),
    path("export/", views.export, name="export"),
]
