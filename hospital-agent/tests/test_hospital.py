import pytest

from hospital import (
    approve_appointment,
    complete_demo_payment,
    create_appointment,
    list_appointments,
    payment_path,
    reject_appointment,
    search_departments,
)


def test_catalog_matches_department() -> None:
    results = search_departments("I have a skin rash", "itching")
    assert results[0]["department"] == "Dermatology"
    assert results[0]["estimated_treatment_range"]["currency"] == "USD"


def test_catalog_falls_back_to_general_medicine() -> None:
    results = search_departments("I feel unwell", "")
    assert results[0]["department"] == "General Medicine"


def test_appointment_and_payment_flow(tmp_path) -> None:
    db_path = str(tmp_path / "appointments.db")
    details = {
        "patient_name": "Demo Patient",
        "contact": "demo@example.com",
        "department": "Dermatology",
        "preferred_time": "Tomorrow at 10:00",
        "reason": "Skin rash",
    }
    first = create_appointment(**details, db_path=db_path)
    duplicate = create_appointment(**details, db_path=db_path)
    assert first["id"] == duplicate["id"]
    assert first["status"] == "pending"
    assert len(list_appointments(db_path=db_path)) == 1

    with pytest.raises(ValueError):
        payment_path(first["id"], db_path=db_path)

    approved = approve_appointment(first["id"], 250, db_path=db_path)
    assert approved["status"] == "approved"
    assert approved["confirmed_amount"] == 250
    assert payment_path(first["id"], db_path=db_path) == f"/pay/{first['id']}"

    paid = complete_demo_payment(first["id"], "success", db_path=db_path)
    assert paid["status"] == "confirmed"
    assert paid["payment_status"] == "paid"
    repeated = complete_demo_payment(first["id"], "success", db_path=db_path)
    assert repeated["id"] == paid["id"]
    assert repeated["payment_status"] == "paid"


def test_rejected_appointment_cannot_be_approved(tmp_path) -> None:
    db_path = str(tmp_path / "appointments.db")
    appointment = create_appointment(
        "Demo Patient",
        "demo@example.com",
        "General Medicine",
        "Tomorrow at 11:00",
        "Fever",
        db_path=db_path,
    )
    rejected = reject_appointment(appointment["id"], db_path=db_path)
    assert rejected["status"] == "rejected"
    with pytest.raises(ValueError):
        approve_appointment(appointment["id"], 100, db_path=db_path)
