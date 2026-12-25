from mistralai import agents

from hospital import (
    create_appointment,
    get_appointment,
    payment_path,
    search_departments,
)


@agents.tool
async def search_department_catalog(reason: str, symptoms: str = "") -> list[dict]:
    """Find demo hospital departments, services, and approximate treatment price ranges."""
    return search_departments(reason, symptoms)


@agents.tool
async def request_appointment(
    patient_name: str,
    contact: str,
    department: str,
    preferred_time: str,
    reason: str,
) -> dict:
    """Create a pending appointment request for hospital staff approval; this does not confirm a booking."""
    return create_appointment(patient_name, contact, department, preferred_time, reason)


@agents.tool
async def get_appointment_status(request_id: str) -> dict:
    """Check the status and demo payment status of an appointment request."""
    appointment = get_appointment(request_id)
    return appointment or {"error": "Appointment not found"}


@agents.tool
async def create_demo_payment_link(request_id: str) -> dict:
    """Return the simulated payment page URL after staff approves the appointment; no real charge is made."""
    try:
        path = payment_path(request_id)
    except ValueError as exc:
        return {"error": str(exc)}
    return {
        "redirect_url": path,
        "demo": True,
        "message": "Simulated payment page only; no real payment or card details.",
    }


agent = agents.Agent(
    model="mistral-medium-latest",
    name="hospital-agent",
    instructions="""You are a hospital patient assistant demo. Help patients describe symptoms and the reason for a visit, suggest a department using only the demo catalog, give approximate prices from that catalog, and request appointments for staff approval.

Follow these rules:
- Never diagnose a disease and never guarantee a final treatment price.
- Ask about urgency. If the patient mentions severe chest pain, trouble breathing, unconsciousness, severe bleeding, or stroke symptoms, tell them to call emergency services now and do not request an appointment.
- Use search_department_catalog before suggesting a department or price. Always say that demo estimates are not final and hospital staff must confirm the price.
- Ask for the patient's name, contact details, and preferred time before calling request_appointment. Explain that the request is pending staff approval and is not a confirmed booking.
- Use get_appointment_status when the patient asks about a request.
- Use create_demo_payment_link only after staff has approved the appointment. The payment page is a simulation and never asks for card details.
- Answer in plain language and keep replies concise.
""",
    tools=[
        search_department_catalog,
        request_appointment,
        get_appointment_status,
        create_demo_payment_link,
    ],
)
