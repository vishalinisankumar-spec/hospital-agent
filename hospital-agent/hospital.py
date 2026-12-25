from __future__ import annotations

import hashlib
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEMO_CURRENCY = "USD"

DEPARTMENTS: list[dict[str, Any]] = [
    {
        "department": "General Medicine",
        "keywords": ("fever", "cough", "cold", "headache", "checkup", "infection", "fatigue", "general"),
        "services": ("Consultation", "General treatment package"),
        "estimate_min": 80,
        "estimate_max": 300,
    },
    {
        "department": "Cardiology",
        "keywords": ("heart", "palpitations", "blood pressure", "cardiac"),
        "services": ("Cardiology consultation", "Cardiac evaluation", "Cardiac treatment package"),
        "estimate_min": 400,
        "estimate_max": 1500,
    },
    {
        "department": "Dermatology",
        "keywords": ("rash", "skin", "acne", "itching", "eczema"),
        "services": ("Dermatology consultation", "Skin treatment package"),
        "estimate_min": 100,
        "estimate_max": 600,
    },
    {
        "department": "Orthopedics",
        "keywords": ("bone", "joint", "knee", "back pain", "fracture", "sprain"),
        "services": ("Orthopedic consultation", "Bone and joint treatment package"),
        "estimate_min": 150,
        "estimate_max": 900,
    },
    {
        "department": "Pediatrics",
        "keywords": ("child", "infant", "baby"),
        "services": ("Pediatric consultation", "Child treatment package"),
        "estimate_min": 100,
        "estimate_max": 500,
    },
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY,
    patient_name TEXT NOT NULL,
    contact TEXT NOT NULL,
    department TEXT NOT NULL,
    preferred_time TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    confirmed_amount REAL,
    currency TEXT NOT NULL,
    payment_status TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""


def database_path() -> str:
    return os.environ.get("HOSPITAL_DB_PATH", str(Path(__file__).with_name("hospital.db")))


@contextmanager
def connection(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path or database_path())
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def search_departments(reason: str, symptoms: str = "") -> list[dict[str, Any]]:
    text = f"{reason} {symptoms}".lower()
    matches: list[tuple[int, dict[str, Any]]] = []
    for entry in DEPARTMENTS:
        score = sum(1 for keyword in entry["keywords"] if keyword in text)
        if score:
            matches.append((score, entry))
    matches.sort(key=lambda item: (-item[0], item[1]["department"]))
    if not matches:
        matches = [(0, DEPARTMENTS[0])]
    results = []
    for _, entry in matches[:3]:
        results.append(
            {
                "department": entry["department"],
                "services": list(entry["services"]),
                "estimated_treatment_range": {
                    "minimum": entry["estimate_min"],
                    "maximum": entry["estimate_max"],
                    "currency": DEMO_CURRENCY,
                },
                "disclaimer": "Demo estimate only; hospital staff must confirm the final price.",
            }
        )
    return results


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["payment_path"] = (
        f"/pay/{data['id']}" if data["status"] in {"approved", "confirmed"} else None
    )
    return data


def create_appointment(
    patient_name: str,
    contact: str,
    department: str,
    preferred_time: str,
    reason: str,
    db_path: str | None = None,
) -> dict[str, Any]:
    values = (patient_name, contact, department, preferred_time, reason)
    normalized = "|".join(value.strip().lower() for value in values)
    request_id = "APT-" + hashlib.sha256(normalized.encode()).hexdigest()[:10].upper()
    with connection(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        if existing:
            return row_to_dict(existing)
        conn.execute(
            """
            INSERT INTO appointments (
                id, patient_name, contact, department, preferred_time, reason,
                status, confirmed_amount, currency, payment_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', NULL, ?, 'unpaid', ?)
            """,
            (
                request_id,
                patient_name.strip(),
                contact.strip(),
                department.strip(),
                preferred_time.strip(),
                reason.strip(),
                DEMO_CURRENCY,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        row = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        return row_to_dict(row)


def get_appointment(request_id: str, db_path: str | None = None) -> dict[str, Any] | None:
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        return row_to_dict(row) if row else None


def list_appointments(
    status: str | None = None, db_path: str | None = None
) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM appointments WHERE status = ? ORDER BY created_at DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM appointments ORDER BY created_at DESC"
            ).fetchall()
        return [row_to_dict(row) for row in rows]


def approve_appointment(
    request_id: str, confirmed_amount: float, db_path: str | None = None
) -> dict[str, Any]:
    if confirmed_amount <= 0:
        raise ValueError("Confirmed amount must be greater than zero")
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError("Appointment not found")
        if row["status"] == "rejected":
            raise ValueError("Rejected appointments cannot be approved")
        if row["payment_status"] == "paid":
            raise ValueError("Paid appointments cannot be changed")
        conn.execute(
            """
            UPDATE appointments
            SET status = 'approved', confirmed_amount = ?, payment_status = 'unpaid'
            WHERE id = ?
            """,
            (confirmed_amount, request_id),
        )
        updated = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        return row_to_dict(updated)


def reject_appointment(request_id: str, db_path: str | None = None) -> dict[str, Any]:
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError("Appointment not found")
        if row["status"] in {"approved", "confirmed"}:
            raise ValueError("Approved appointments cannot be rejected")
        conn.execute(
            "UPDATE appointments SET status = 'rejected' WHERE id = ?", (request_id,)
        )
        updated = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        return row_to_dict(updated)


def payment_path(request_id: str, db_path: str | None = None) -> str:
    appointment = get_appointment(request_id, db_path)
    if not appointment:
        raise ValueError("Appointment not found")
    if appointment["status"] not in {"approved", "confirmed"}:
        raise ValueError("Appointment must be approved by staff before payment")
    return f"/pay/{request_id}"


def complete_demo_payment(
    request_id: str, outcome: str, db_path: str | None = None
) -> dict[str, Any]:
    if outcome not in {"success", "failure"}:
        raise ValueError("Payment outcome must be success or failure")
    with connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError("Appointment not found")
        if row["status"] not in {"approved", "confirmed"}:
            raise ValueError("Appointment must be approved by staff before payment")
        if row["payment_status"] == "paid":
            return row_to_dict(row)
        if outcome == "success":
            conn.execute(
                """
                UPDATE appointments
                SET payment_status = 'paid', status = 'confirmed'
                WHERE id = ?
                """,
                (request_id,),
            )
        else:
            conn.execute(
                "UPDATE appointments SET payment_status = 'failed' WHERE id = ?",
                (request_id,),
            )
        updated = conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (request_id,)
        ).fetchone()
        return row_to_dict(updated)
