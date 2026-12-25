# Hospital Agent Demo

A self-hosted hospital patient assistant built with the [Mistral Agents SDK](https://docs.mistral.ai/studio/agents/overview). It uses a demo department catalog, pending appointment requests with staff approval, and simulated payment redirects.

> Demo only: no diagnoses, real appointments, real payments, card collection, or real patient data. Do not expose this prototype with real patient information.

## Run the agent

Create a Mistral API key at [Studio API keys](https://console.mistral.ai/api-keys), then put it in `.env` as `MISTRAL_API_KEY`. Never commit `.env`.

```bash
uv run --env-file .env agents info
uv run --env-file .env agents serve
```

In another terminal, chat with the served agent:

```bash
mistral agents chat hospital-agent
```

`agents serve` also prints a Vibe Code Web chat link for the agent.

## Run the demo web pages

With the agent worker running, start the web app on loopback:

```bash
uv run --env-file .env uvicorn webapp:app --host 127.0.0.1 --port 8000
```

Open:

- Patient chat: `http://127.0.0.1:8000/`
- Staff approval queue: `http://127.0.0.1:8000/staff`

The staff queue approves or rejects requests and sets a confirmed demo amount. The payment page simulates gateway success or failure and never collects card details.

For a hospital server, run the web app behind HTTPS and a reverse proxy. Production use also requires staff authentication, patient privacy controls, a real scheduling integration, and a real hosted payment gateway.

## Test

```bash
uv run pytest
```

The database is stored in `hospital.db` by default. Set `HOSPITAL_DB_PATH` to use another location.
