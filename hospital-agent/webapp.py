from __future__ import annotations

import html
import json
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from mistralai import agents
from pydantic import BaseModel, Field

from hospital import (
    approve_appointment,
    complete_demo_payment,
    get_appointment,
    list_appointments,
    reject_appointment,
)

app = FastAPI(title="Hospital Agent Demo")
_loaded_agent: Any = None

PATIENT_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hospital Assistant Demo</title>
<style>
body { font-family: sans-serif; background: #f4f6f8; margin: 0; padding: 2rem; }
main { max-width: 720px; margin: auto; background: white; padding: 1.5rem; border-radius: 12px; }
.warning { color: #8a4b00; background: #fff4e5; padding: 0.75rem; border-radius: 8px; }
#messages { min-height: 180px; margin: 1rem 0; }
.message { padding: 0.6rem; margin: 0.4rem 0; border-radius: 8px; background: #eef2f7; white-space: pre-wrap; }
input { width: 70%; padding: 0.7rem; }
button { padding: 0.7rem 1rem; margin: 0.2rem; cursor: pointer; }
</style>
</head>
<body>
<main>
<h1>Hospital Assistant Demo</h1>
<p class="warning">Demo only. No diagnoses, real appointments, real payments, or real patient data.</p>
<div id="messages"></div>
<input id="message" placeholder="Describe your symptoms and reason for visit" autofocus>
<button id="send">Send</button>
<button id="new-chat">New conversation</button>
</main>
<script>
let sessionId = localStorage.getItem('hospitalSessionId') || '';
const messages = document.getElementById('messages');
const input = document.getElementById('message');

function addMessage(role, text) {
  const line = document.createElement('div');
  line.className = 'message';
  line.textContent = role + ': ' + text;
  messages.appendChild(line);
}

async function sendMessage() {
  const text = input.value.trim();
  if (!text) return;
  addMessage('You', text);
  input.value = '';
  const response = await fetch('/api/chat/messages', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({message: text, session_id: sessionId || null})
  });
  const data = await response.json();
  if (!response.ok) {
    addMessage('Error', data.detail || 'Request failed');
    return;
  }
  sessionId = data.session_id;
  localStorage.setItem('hospitalSessionId', sessionId);
  addMessage('Hospital agent', data.text);
}

document.getElementById('send').addEventListener('click', sendMessage);
input.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') sendMessage();
});
document.getElementById('new-chat').addEventListener('click', () => {
  sessionId = '';
  localStorage.removeItem('hospitalSessionId');
  messages.textContent = '';
  addMessage('Hospital agent', 'New demo conversation started.');
});
addMessage('Hospital agent', sessionId ? 'Continue your previous demo conversation by sending a message.' : 'Hello. Describe your symptoms and reason for visit.');
</script>
</body>
</html>
"""

STAFF_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Staff Appointment Approval</title>
<style>
body { font-family: sans-serif; background: #f4f6f8; margin: 0; padding: 2rem; }
main { max-width: 900px; margin: auto; }
.card { background: white; padding: 1rem; margin: 1rem 0; border-radius: 12px; }
.warning { color: #8a4b00; background: #fff4e5; padding: 0.75rem; border-radius: 8px; }
input, button { padding: 0.6rem; margin: 0.3rem; }
#error { color: #a40000; }
</style>
</head>
<body>
<main>
<h1>Staff Appointment Approval</h1>
<p class="warning">Demo only. Approve a request and enter a confirmed demo amount. No real booking or charge occurs.</p>
<p id="error"></p>
<div id="appointments"></div>
</main>
<script>
function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

async function loadAppointments() {
  const response = await fetch('/api/staff/appointments');
  const data = await response.json();
  const container = document.getElementById('appointments');
  container.textContent = '';
  data.appointments.forEach((item) => {
    const card = element('div', '');
    card.className = 'card';
    card.appendChild(element('h2', item.id + ' — ' + item.department));
    card.appendChild(element('p', 'Patient: ' + item.patient_name));
    card.appendChild(element('p', 'Contact: ' + item.contact));
    card.appendChild(element('p', 'Preferred time: ' + item.preferred_time));
    card.appendChild(element('p', 'Reason: ' + item.reason));
    card.appendChild(element('p', 'Status: ' + item.status + ' / payment: ' + item.payment_status));
    if (item.payment_path) {
      const link = element('a', 'Demo payment page');
      link.href = item.payment_path;
      card.appendChild(link);
    }
    if (item.status === 'pending') {
      const amount = document.createElement('input');
      amount.type = 'number';
      amount.min = '1';
      amount.step = '0.01';
      amount.placeholder = 'Confirmed demo amount';
      const approve = element('button', 'Approve');
      const reject = element('button', 'Reject');
      approve.addEventListener('click', async () => {
        const resultResponse = await fetch('/api/staff/appointments/' + item.id + '/approve', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({confirmed_amount: Number(amount.value)})
        });
        const result = await resultResponse.json();
        if (!resultResponse.ok) {
          document.getElementById('error').textContent = result.detail;
          return;
        }
        document.getElementById('error').textContent = '';
        await loadAppointments();
      });
      reject.addEventListener('click', async () => {
        const resultResponse = await fetch('/api/staff/appointments/' + item.id + '/reject', {method: 'POST'});
        const result = await resultResponse.json();
        if (!resultResponse.ok) {
          document.getElementById('error').textContent = result.detail;
          return;
        }
        await loadAppointments();
      });
      card.appendChild(amount);
      card.appendChild(approve);
      card.appendChild(reject);
    }
    container.appendChild(card);
  });
}

loadAppointments();
</script>
</body>
</html>
"""

PAYMENT_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Demo Payment</title>
<style>
body { font-family: sans-serif; background: #f4f6f8; margin: 0; padding: 2rem; }
main { max-width: 560px; margin: auto; background: white; padding: 1.5rem; border-radius: 12px; }
.warning { color: #8a4b00; background: #fff4e5; padding: 0.75rem; border-radius: 8px; }
button { padding: 0.7rem 1rem; margin: 0.3rem; cursor: pointer; }
</style>
</head>
<body>
<main>
<h1>Demo Payment</h1>
<p class="warning">This simulates a hosted payment gateway redirect. No real charge occurs and no card details are collected.</p>
<p>Appointment: __REQUEST_ID_TEXT__</p>
<p>Department: __DEPARTMENT__</p>
<p>Amount: __AMOUNT__ __CURRENCY__</p>
<p>Status: __STATUS__</p>
<div id="actions">__ACTIONS__</div>
<p id="result"></p>
</main>
<script>
const requestId = __REQUEST_ID_JSON__;
async function completePayment(outcome) {
  const response = await fetch('/api/payments/' + requestId + '/complete', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({outcome: outcome})
  });
  const data = await response.json();
  document.getElementById('result').textContent = response.ok ? 'Demo payment status: ' + data.payment_status : data.detail;
  if (response.ok) setTimeout(() => location.reload(), 500);
}
const successButton = document.getElementById('success');
const failureButton = document.getElementById('failure');
if (successButton) successButton.addEventListener('click', () => completePayment('success'));
if (failureButton) failureButton.addEventListener('click', () => completePayment('failure'));
</script>
</body>
</html>
"""


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    session_id: str | None = None


class ApprovalRequest(BaseModel):
    confirmed_amount: float = Field(gt=0)


class PaymentRequest(BaseModel):
    outcome: str


def get_agent() -> Any:
    global _loaded_agent
    if _loaded_agent is None:
        _loaded_agent = agents.Agent.load_from(agent_name="hospital-agent")
    return _loaded_agent


@app.get("/", response_class=HTMLResponse)
def patient_page() -> str:
    return PATIENT_PAGE


@app.get("/staff", response_class=HTMLResponse)
def staff_page() -> str:
    return STAFF_PAGE


@app.post("/api/chat/messages")
async def chat(request: ChatRequest) -> dict[str, Any]:
    agent = get_agent()
    session = agent.session(request.session_id) if request.session_id else await agent.start_session()
    state = await session.run(request.message)
    while isinstance(state, agents.Busy):
        state = await state.turn.result()
    if isinstance(state, agents.Completed):
        return {
            "session_id": state.session_id,
            "status": "completed",
            "text": state.text,
        }
    return {
        "session_id": getattr(state, "session_id", request.session_id),
        "status": type(state).__name__,
        "text": "The request is not complete yet. Please try again.",
    }


@app.get("/api/staff/appointments")
def staff_appointments(status: str | None = None) -> dict[str, Any]:
    return {"appointments": list_appointments(status=status)}


@app.post("/api/staff/appointments/{request_id}/approve")
def approve(request_id: str, request: ApprovalRequest) -> dict[str, Any]:
    try:
        return approve_appointment(request_id, request.confirmed_amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/staff/appointments/{request_id}/reject")
def reject(request_id: str) -> dict[str, Any]:
    try:
        return reject_appointment(request_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/payments/{request_id}/complete")
def complete_payment(request_id: str, request: PaymentRequest) -> dict[str, Any]:
    try:
        return complete_demo_payment(request_id, request.outcome)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/pay/{request_id}", response_class=HTMLResponse)
def payment_page(request_id: str) -> str:
    appointment = get_appointment(request_id)
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    can_pay = appointment["status"] == "approved" and appointment["payment_status"] != "paid"
    if can_pay:
        actions = '<button id="success">Simulate successful payment</button><button id="failure">Simulate failed payment</button>'
    elif appointment["payment_status"] == "paid":
        actions = "<p>Demo payment completed.</p>"
    elif appointment["status"] == "pending":
        actions = "<p>Waiting for staff approval.</p>"
    elif appointment["status"] == "rejected":
        actions = "<p>This appointment request was rejected.</p>"
    else:
        actions = "<p>No payment action is available.</p>"
    amount = appointment["confirmed_amount"]
    amount_text = "Not set" if amount is None else f"{amount:.2f}"
    page = PAYMENT_PAGE.replace("__REQUEST_ID_TEXT__", html.escape(request_id))
    page = page.replace("__REQUEST_ID_JSON__", json.dumps(request_id))
    page = page.replace("__DEPARTMENT__", html.escape(appointment["department"]))
    page = page.replace("__AMOUNT__", html.escape(amount_text))
    page = page.replace("__CURRENCY__", html.escape(appointment["currency"]))
    page = page.replace("__STATUS__", html.escape(f"{appointment['status']} / {appointment['payment_status']}"))
    page = page.replace("__ACTIONS__", actions)
    return page
