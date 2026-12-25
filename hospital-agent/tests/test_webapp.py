import pytest
from fastapi.testclient import TestClient

from hospital import create_appointment
from webapp import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("HOSPITAL_DB_PATH", str(tmp_path / "webapp.db"))
    with TestClient(app) as test_client:
        yield test_client


def test_patient_and_staff_pages(client: TestClient) -> None:
    patient = client.get("/")
    assert patient.status_code == 200
    assert "Demo only" in patient.text
    staff = client.get("/staff")
    assert staff.status_code == 200
    assert "Staff Appointment Approval" in staff.text


def test_staff_approval_and_demo_payment(client: TestClient) -> None:
    appointment = create_appointment(
        "Demo Patient",
        "demo@example.com",
        "Dermatology",
        "Tomorrow at 10:00",
        "Skin rash",
    )
    response = client.post(
        f"/api/staff/appointments/{appointment['id']}/approve",
        json={"confirmed_amount": 250},
    )
    assert response.status_code == 200
    approved = response.json()
    assert approved["status"] == "approved"

    payment_page = client.get(approved["payment_path"])
    assert payment_page.status_code == 200
    assert "250.00" in payment_page.text
    assert "No real charge" in payment_page.text

    completed = client.post(
        f"/api/payments/{appointment['id']}/complete",
        json={"outcome": "success"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "confirmed"
    assert completed.json()["payment_status"] == "paid"

    paid_page = client.get(approved["payment_path"])
    assert "Demo payment completed" in paid_page.text
