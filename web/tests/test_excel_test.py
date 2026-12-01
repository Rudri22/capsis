import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import Workbook

from core.models import Term
from workflow.excel_test import HEADERS

pytestmark = pytest.mark.django_db


def demo_workbook(registration):
    book = Workbook()
    book.remove(book.active)
    data = {
        "Catalog": [
            ["EECE 299Z", "99001", "1", 28, 28, "Demo A", "MW", "09:00", "09:50"],
            ["MATH 299Z", "99011", "1", 20, 20, "Demo B", "TR", "09:00", "09:50"],
        ],
        "Rooms": [["Demo A", 35, "confirmed"], ["Demo B", 30, "confirmed"]],
        "Allowances": [["EECE 299Z", 1]],
        "Requests": [["299990001", "CCE", "E3", "EECE 299Z", "99001", "no"]],
        "Registrations": [["299990001", registration]],
    }
    for name, headings in HEADERS.items():
        sheet = book.create_sheet(name)
        sheet.append(headings)
        for row in data[name]:
            sheet.append(row)
    file = io.BytesIO()
    book.save(file)
    book.close()
    return SimpleUploadedFile("test.xlsx", file.getvalue())


def test_excel_test_rejects_unmatched_crn_without_creating_a_semester(client, admin_user, settings):
    settings.DEBUG = True
    client.force_login(admin_user)
    response = client.post(reverse("workflow:excel_test"), {"workbook": demo_workbook("99999")})
    assert b"is not in this semester" in response.content
    assert not Term.objects.filter(code="209910").exists()


def test_excel_test_can_run_twice_through_normal_generation(client, admin_user, settings):
    settings.DEBUG = True
    client.force_login(admin_user)
    workspace = reverse("workflow:excel_test")
    response = client.post(workspace, {"workbook": demo_workbook("99011")}, follow=True)
    term = response.context["term"]
    assert response.context["collection"]["stage"] == "schedule_excel"
    assert term.department_schedules.get().student == term.requests.get().student
    action = reverse("workflow:action") + f"?term={term.pk}"
    client.post(action, {"action": "generate"})
    assert not term.plans.exists()
    xlsx = client.post(
        reverse("workflow:department_schedule_training", args=[term.pk]),
        {"identity": "pseudonym"},
    )
    assert xlsx.content.startswith(b"PK")
    response = client.post(action, {"action": "generate"}, follow=True)
    assert response.context["plan"].items.get().section.crn == "99001"
    again = client.post(workspace, {"workbook": demo_workbook("99011")}, follow=True)
    assert again.context["term"] != term and term.plans.count() == 1
    assert again.context["collection"]["stage"] == "schedule_excel"
    settings.DEBUG = False
    assert client.get(workspace).status_code == 404
