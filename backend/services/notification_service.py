import httpx

from backend.core.config import settings


def notify_ticket_created(
    *,
    ticket_id: str,
    question: str,
    department: str | None = None,
) -> None:

    token = settings.n8n_webhook_token.get_secret_value()

    if not token.strip():
        raise ValueError("N8N_WEBHOOK_TOKEN is missing")

    payload = {
        "event": "ticket.created",
        "ticket_id": ticket_id,
        "department": department,
        "status": "open",
        "question": question,
    }

    response = httpx.post(
        settings.n8n_webhook_url,
        headers={
            "X-Cogniflow-Token": token,
        },
        json=payload,
        timeout=10.0,
        trust_env=False,
    )

    response.raise_for_status()