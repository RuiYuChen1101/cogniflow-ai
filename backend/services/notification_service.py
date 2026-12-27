import httpx

from backend.core.config import settings


# Send an authenticated webhook request to n8n
def _send_webhook(
    url: str,
    payload: dict,
) -> None:

    token = settings.n8n_webhook_token.get_secret_value()

    if not token.strip():
        raise ValueError("N8N_WEBHOOK_TOKEN is missing")

    response = httpx.post(
        url,
        headers={
            "X-Cogniflow-Token": token,
        },
        json=payload,
        timeout=10.0,
        trust_env=False,
    )

    response.raise_for_status()


# Notify assistant support about a new ticket
def notify_ticket_created(
    *,
    ticket_id: str,
    question: str,
    department: str | None = None,
) -> None:

    payload = {
        "event": "ticket.created",
        "ticket_id": ticket_id,
        "department": department,
        "status": "open",
        "question": question,
    }

    _send_webhook(
        settings.n8n_webhook_url,
        payload,
    )


# Notify the user about the resolution
def notify_ticket_resolved(
    *,
    ticket_id: str,
    requester_email: str,
    question: str,
    resolution: str,
    feedback_token: str | None = None,
) -> None:

    payload = {
        "event": "ticket.resolved",
        "ticket_id": ticket_id,
        "requester_email": requester_email,
        "question": question,
        "resolution": resolution,
        "status": "resolved",
        "feedback_token": feedback_token,
    }

    _send_webhook(
        settings.n8n_resolved_webhook_url,
        payload,
    )