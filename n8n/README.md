# n8n Ticket Notification Automation

## Overview

Cogniflow AI uses n8n to automate support ticket notifications
when the RAG system cannot answer an employee's question and
the employee requests human assistance.

The notification system uses the Transactional Outbox pattern
to persist notification events alongside support tickets.

## Architecture

```mermaid
flowchart TD
    A[LangGraph] --> B[Ticket Service]
    B --> C[(PostgreSQL)]
    C --> D[Tickets]
    C --> E[Outbox Events]
    E --> F[Notification Worker]
    F --> G[Notification Service]
    G --> H[n8n Webhook]
    H --> I[SMTP]
    I --> J[Mailpit]
```

## Technologies

| Technology | Purpose |
|---|---|
| n8n | Workflow automation |
| Mailpit | Local email testing |
| PostgreSQL | Persistent event storage |
| SQLAlchemy | Database operations |
| HTTPX | Webhook communication |
| Docker Compose | Service orchestration |

## Prerequisites

- Python 3.13
- Docker and Docker Compose
- Project dependencies installed
- PostgreSQL database configured

Run the following commands from the project root using an
activated Python virtual environment.

## 1. Environment Configuration

Copy `.env.example` to `.env` if it does not already exist.

Generate a secure webhook token.

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Configure the following environment variables.

```env
N8N_WEBHOOK_URL=http://localhost:5678/webhook/ticket-created
N8N_WEBHOOK_TOKEN=your_generated_token
```

Never commit real credentials to version control.

## 2. Start Infrastructure

```bash
docker compose up -d
```

Verify the running services.

```bash
docker compose ps
```

| Service | Address |
|---|---|
| n8n | http://localhost:5678 |
| Mailpit | http://localhost:8025 |
| PostgreSQL | localhost:5432 |

Apply database migrations.

```bash
python -m alembic upgrade head
```

## 3. Import the n8n Workflow

1. Open http://localhost:5678.
2. Complete the initial account setup if required.
3. Create a new workflow.
4. Select Import JSON from the workflow menu.
5. Import `n8n/workflows/ticket_created.json`.
6. Configure the credentials described below.

## 4. Configure Credentials

### Webhook Header Authentication

Create a Header Auth credential in the Webhook node.

| Property | Value |
|---|---|
| Name | X-Cogniflow-Token |
| Value | Same token as N8N_WEBHOOK_TOKEN |

### SMTP Configuration

Create an SMTP credential in the Send an Email node.

| Property | Value |
|---|---|
| Host | mailpit |
| Port | 1025 |
| Username | Leave empty |
| Password | Leave empty |
| SSL/TLS | Disabled |
| Disable STARTTLS | Enabled |

The hostname `mailpit` resolves through the Docker Compose
network shared by n8n and Mailpit.

### Publish Workflow

Save and publish the workflow.

The production webhook endpoint is:

```text
POST http://localhost:5678/webhook/ticket-created
```

## 5. Start the Notification Worker

Run the worker in a dedicated terminal.

```bash
python -m backend.workers.notification_worker
```

The worker continuously polls PostgreSQL for available
notification events.

## 6. Test the Integration

Open another terminal and start Python.

```bash
python
```

Create a test ticket.

```python
from uuid import uuid4
from backend.services.ticket_service import create_ticket

ticket_id = create_ticket(
    thread_id=uuid4(),
    question="I cannot access the internal HR portal.",
)

print(ticket_id)
```

Verify that:

- A new ticket exists in PostgreSQL.
- A corresponding outbox event is created.
- The worker processes the event.
- The event status changes to `sent`.
- Mailpit receives the notification.

## Event Payload

Example webhook request body:

```json
{
    "event": "ticket.created",
    "ticket_id": "c2ff6992-1fb1-45f1-b2d5-6cb26831a35d",
    "department": null,
    "status": "open",
    "question": "I cannot access the internal HR portal."
}
```

## Reliability

The notification system implements:

- Transactional Outbox pattern
- Idempotent ticket creation
- Unique event constraints
- Background event processing
- Exponential backoff
- Expired lease recovery
- PostgreSQL row-level locking with SKIP LOCKED

### Event States

| State | Description |
|---|---|
| pending | Waiting for processing or retry |
| processing | Claimed by a worker |
| sent | Webhook processing succeeded |
| failed | Maximum attempts reached |

### Retry Policy

| Attempt | Delay after failure |
|---|---|
| 1 | 5 seconds |
| 2 | 10 seconds |
| 3 | 20 seconds |
| 4 | 40 seconds |
| 5 | Marked as failed |

Worker configuration:

| Parameter | Value |
|---|---|
| Maximum attempts | 5 |
| Lease duration | 60 seconds |
| Polling interval | 2 seconds |
| Database retry interval | 5 seconds |

The system retries delivery after transient failures.
Duplicate notifications remain possible if a worker crashes
after successful delivery but before recording the result.

## Automated Tests

Run the notification worker tests.

```bash
python -m pytest tests/test_notification_worker.py -v
```

Run the complete test suite.

```bash
python -m pytest -v
```

## Security

- Webhook authentication uses a shared secret.
- Credentials are configured separately from exported workflows.
- Sensitive configuration is loaded from environment variables.
- Mailpit captures test emails locally.

This configuration is intended for local development.