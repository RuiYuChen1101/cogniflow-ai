import logging
import time
from datetime import UTC, datetime, timedelta

import httpx
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.config import settings
from backend.db.database import SessionLocal
from backend.db.models import KnowledgeEntry, OutboxEvent
from backend.services.knowledge_pipeline import process_ticket_knowledge

MAX_ATTEMPTS = 5
LEASE_SECONDS = 900

logger = logging.getLogger(__name__)


def process_one(client: QdrantClient) -> str:

    with SessionLocal.begin() as db:

        event = db.scalar(
            select(OutboxEvent)
            .where(
                OutboxEvent.event_type == "knowledge.requested",
                OutboxEvent.status.in_(["pending", "processing"]),
                OutboxEvent.available_at <= datetime.now(UTC),
            )
            .order_by(OutboxEvent.available_at, OutboxEvent.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        if event is None:
            return "idle"

        if event.attempts >= MAX_ATTEMPTS:
            event.status = "failed"
            event.last_error = "Final attempt expired"
            return "failed"

        event.status = "processing"
        event.attempts += 1

        event.available_at = datetime.now(UTC) + timedelta(
            seconds=LEASE_SECONDS
        )

        event_id = event.id
        ticket_id = event.ticket_id
        attempt = event.attempts

    knowledge_id = None
    error = None

    try:
        # The pipeline manages its own transactions
        with SessionLocal() as db:

            knowledge_id = process_ticket_knowledge(
                db,
                client,
                ticket_id,
            )

    except (
        httpx.HTTPError,
        ResponseHandlingException,
        UnexpectedResponse,
        SQLAlchemyError,
        ValueError,
        RuntimeError,
        KeyError,
    ) as exc:

        error = type(exc).__name__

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

        status = db.scalar(
            select(KnowledgeEntry.status).where(
                KnowledgeEntry.source_ticket_id == ticket_id
            )
        )

        if status == "indexed":
            error = None

        elif error is None and (
            status is not None or knowledge_id is not None
        ):
            error = f"Index status: {status}"

        event.last_error = error

        if error is None:

            event.status = "sent"
            event.sent_at = datetime.now(UTC)

            return "indexed" if status == "indexed" else "skipped"

        if attempt >= MAX_ATTEMPTS:

            event.status = "failed"

        else:

            event.status = "pending"

            delay = 5 * 2 ** (attempt - 1)

            event.available_at = datetime.now(UTC) + timedelta(
                seconds=delay
            )

        logger.warning(
            "Event %s attempt %s: %s",
            event_id,
            attempt,
            error,
        )

        return event.status


# Monitor knowledge events continuously
def run_worker() -> None:

    client = QdrantClient(url=settings.qdrant_url)

    try:
        while True:

            try:

                result = process_one(client)

                if result == "idle":
                    time.sleep(2)

                else:
                    logger.info(
                        "Knowledge event: %s",
                        result,
                    )

            except SQLAlchemyError as exc:

                logger.error(
                    "Database error: %s",
                    type(exc).__name__,
                )

                time.sleep(5)

    except KeyboardInterrupt:

        logger.info("Knowledge worker stopped")

    finally:

        client.close()


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    run_worker()