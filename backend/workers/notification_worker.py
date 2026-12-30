import logging
import time
from datetime import UTC, datetime, timedelta

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.feedback_token import decrypt_feedback_token
from backend.db.database import SessionLocal
from backend.db.models import OutboxEvent
from backend.services.notification_service import notify_ticket_created, notify_ticket_resolved

MAX_ATTEMPTS = 5
LEASE_SECONDS = 60

POLL_INTERVAL = 2
DATABASE_RETRY_INTERVAL = 5

logger = logging.getLogger(__name__)

def process_one() -> str:

    # Claim an event
    with SessionLocal.begin() as db:

        stmt = (
            select(OutboxEvent)
            .where(
                OutboxEvent.status.in_(["pending", "processing"]),
                OutboxEvent.event_type.in_(["ticket.created", "ticket.resolved"]),
                OutboxEvent.available_at <= datetime.now(UTC),
            )
            .order_by(OutboxEvent.available_at, OutboxEvent.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        event = db.scalar(stmt)

        if event is None:
            return "idle"

        if event.attempts >= MAX_ATTEMPTS:
            event.status = "failed"
            event.last_error = "Final attempt expired; delivery unknown"
            return "failed"
        
        event.status = "processing"
        event.attempts += 1

        event.available_at = datetime.now(UTC) + timedelta(
            seconds=LEASE_SECONDS
        )

        event_id = event.id
        event_type = event.event_type
        attempt = event.attempts
        payload = event.payload

        event.available_at = datetime.now(UTC) + timedelta(
            seconds=60
        )

        event_id = event.id
        payload = event.payload


    # Send notification
    error = None
    try:
        if event_type == "ticket.created":

            notify_ticket_created(
                ticket_id=payload["ticket_id"],
                question=payload["question"],
                department=payload.get("department"),
            )

        elif event_type == "ticket.resolved":

            encrypted_token = payload.get(
                "encrypted_feedback_token"
            )

            feedback_token = None

            if encrypted_token is not None:

                feedback_token = decrypt_feedback_token(
                    encrypted_token
                )

            notify_ticket_resolved(
                ticket_id=payload["ticket_id"],
                requester_email=payload["requester_email"],
                question=payload["question"],
                resolution=payload["resolution"],
                feedback_token=feedback_token,
            )

        else:
            raise ValueError("Unsupported event type")

    except httpx.HTTPStatusError as exc:
        error = f"HTTP {exc.response.status_code}"

    except (
        httpx.RequestError,
        ValueError,
        KeyError,
        InvalidToken,
    ) as exc:

        error = type(exc).__name__

    # Update event status
    with SessionLocal.begin() as db:

        event = db.get(
            OutboxEvent,
            event_id,
            with_for_update=True,
        )

        if (
            event is None
            or event.status != "processing"
            or event.attempts != attempt
        ):
            return "stale"

        event.last_error = error

        if error is None:

            event.status = "sent"
            event.sent_at = datetime.now(UTC)

        elif attempt >= MAX_ATTEMPTS:

            event.status = "failed"

        else:
            
            event.status = "pending"

            delay = 5 * 2 ** (attempt - 1)

            event.available_at = datetime.now(UTC) + timedelta(
                seconds=delay
            )

        return event.status

# Monitoring Continuosly Events
def run_worker() -> None:

    logger.info("Notification worker started")

    try:
        while True:

            try:
                result = process_one()

                if result == "idle":
                    time.sleep(POLL_INTERVAL)

                else:
                    logger.info(
                        "Event processing result: %s",
                        result,
                    )

            except SQLAlchemyError as exc:

                logger.error(
                    "Database error: %s",
                    type(exc).__name__,
                )

                time.sleep(DATABASE_RETRY_INTERVAL)

    except KeyboardInterrupt:

        logger.info("Notification worker stopped")


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    run_worker()