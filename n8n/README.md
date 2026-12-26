# n8n Human Support Automation

## Overview

Cogniflow AI integrates n8n with FastAPI, LangGraph and
PostgreSQL to automate the human support lifecycle.

When the RAG system cannot answer an employee's question,
the employee can request human assistance.

The system creates a support ticket, notifies the support
team, collects a human-provided resolution and delivers
the resolution to the employee.

Notification delivery uses the Transactional Outbox pattern
with asynchronous processing and automatic retries.

## Architecture

```mermaid
flowchart TD
    A[Employee Question] --> B[RAG]
    B --> C{Answerable?}
    C -->|Yes| D[AI Response]
    C -->|No| E[LangGraph Confirmation]
    E --> F{Approved?}
    F -->|No| G[Declined]
    F -->|Yes| H[Create Ticket]
    H --> I[(PostgreSQL Outbox)]
    I --> J[Notification Worker]
    J --> K{Event Type}
    K -->|ticket.created| L[Notify Support Team]
    L --> M[Resolution Form]
    M --> N[FastAPI Ticket Resolution]
    N --> I
    K -->|ticket.resolved| O[Notify Employee]
```

## Technologies

| Technology | Purpose |
|---|---|
| FastAPI | REST API and ticket management |
| LangGraph | Human-in-the-loop orchestration |
| n8n | Workflow automation |
| PostgreSQL | Ticket and event persistence |
| SQLAlchemy | Database operations |
| HTTPX | Webhook communication |
| Mailpit | Local SMTP testing |
| Docker Compose | Infrastructure orchestration |
| Pytest | Automated testing |

## Workflows

| Workflow | Trigger | Purpose |
|---|---|---|
| Ticket Notification | Webhook | Notify the support team |
| Ticket Resolution | Form Trigger | Collect human resolutions |
| Ticket Resolved Notification | Webhook | Notify the employee |

### 1. Ticket Notification

File: [ticket_created.json](workflows/ticket_created.json)

Receives a `ticket.created` event and sends an HTML
notification email to the support team.

The email includes:

- Ticket ID
- Employee question
- Department
- Ticket status
- A link to the resolution form

### 2. Ticket Resolution

File: [ticket_resolution.json](workflows/ticket_resolution.json)

Provides a form that allows support staff to submit
a resolution for an existing ticket.

The workflow retrieves the current ticket status and
determines the appropriate action.

```mermaid
flowchart TD
    A[Form Submission] --> B[Get Ticket]
    B --> C{Ticket Status}
    C -->|open| D[Start Ticket]
    C -->|in_progress| E[Resolve Ticket]
    D --> E
    C -->|resolved| F[Already Resolved]
    C -->|closed| G[Already Closed]
    E --> H[Resolution Success]
```

### 3. Ticket Resolved Notification

File: [ticket_resolved.json](workflows/ticket_resolved.json)

Receives a `ticket.resolved` event and sends the
human-provided resolution to the requesting employee.

The email includes:

- Ticket ID
- Original question
- Resolution
- Updated ticket status

## Prerequisites

- Python 3.13
- Docker and Docker Compose
- Project dependencies installed
- PostgreSQL configured
- Activated Python virtual environment

Run all commands from the project root.

## 1. Environment Configuration

Copy `.env.example` to `.env` if it does not already exist.

Generate a secure webhook token.

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Configure the following environment variables.

```env
N8N_WEBHOOK_URL=http://localhost:5678/webhook/ticket-created
N8N_RESOLVED_WEBHOOK_URL=http://localhost:5678/webhook/ticket-resolved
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
| Qdrant | http://localhost:6333 |
| FastAPI | http://localhost:8000 |

FastAPI runs separately from Docker Compose.

Apply database migrations.

```bash
python -m alembic upgrade head
```

Initialize the LangGraph checkpoint tables if required.

```bash
python -m backend.db.checkpoints
```

## 3. Import Workflows

Open http://localhost:5678 and complete the initial
account setup.

Create a separate workflow for each JSON file.

Use the workflow menu to import the following files.

- `n8n/workflows/ticket_created.json`
- `n8n/workflows/ticket_resolution.json`
- `n8n/workflows/ticket_resolved.json`

Exported workflows do not include local credential
references. Configure them before publishing.

## 4. Configure Credentials

### Webhook Header Authentication

Create a Header Auth credential.

| Property | Value |
|---|---|
| Name | X-Cogniflow-Token |
| Value | Same value as N8N_WEBHOOK_TOKEN |

Assign this credential to both Webhook nodes.

- Ticket Notification
- Ticket Resolved Notification

### SMTP Configuration

Create an SMTP credential named `Cogniflow Mailpit`.

| Property | Value |
|---|---|
| Host | mailpit |
| Port | 1025 |
| Username | Leave empty |
| Password | Leave empty |
| SSL/TLS | Disabled |
| Disable STARTTLS | Enabled |

Assign the SMTP credential to both email notification nodes.

The hostname `mailpit` resolves through the Docker Compose
network shared by n8n and Mailpit.

### Ticket Resolution Form

Verify the form path.

```text
ticket-resolution
```

Required form fields:

| Field | Type |
|---|---|
| ticket_id | Text Input |
| resolution | Textarea |

If form authentication is enabled, configure the
corresponding credential before publishing.

### Backend Connectivity

The resolution workflow communicates with FastAPI
through the following address.

```text
http://host.docker.internal:8000
```

This configuration assumes Docker Desktop and a backend
running on the host machine.

## 5. Publish Workflows

Save and publish all three workflows.

| Method | Production endpoint |
|---|---|
| POST | /webhook/ticket-created |
| GET | /form/ticket-resolution |
| POST | /webhook/ticket-resolved |

Ensure both Webhook nodes respond when the last
workflow node finishes.

## 6. Start Backend Services

### Terminal 1 - FastAPI

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --reload
```

Open the API documentation.

http://localhost:8000/docs

### Terminal 2 - Notification Worker

```bash
python -m backend.workers.notification_worker
```

The worker continuously polls PostgreSQL for available
notification events.

## 7. End-to-End Integration Test

### Create a support ticket

Open another terminal and start Python.

```bash
python
```

```python
from uuid import uuid4
from backend.services.ticket_service import create_ticket

ticket_id = create_ticket(
    thread_id=uuid4(),
    question="I cannot access the internal HR portal.",
    requester_email="employee@cogniflow.example",
)

print(ticket_id)
```

### Process the ticket

1. Open http://localhost:8025.
2. Locate the new support notification.
3. Click View & Process Ticket.
4. Verify the prefilled ticket ID.
5. Enter a resolution.
6. Submit the form.

Example resolution:

```text
Your HR portal access has been restored.
Please sign out and sign in again using your corporate credentials.
```

### Verify employee notification

Open Mailpit and verify that the employee receives
a resolution email containing the original question,
ticket ID and submitted resolution.

### Verify database events

```bash
docker compose exec postgres psql -U cogniflow -d cogniflow
```

Replace the placeholder with the generated ticket ID.

```sql
SELECT
    event_type,
    status,
    attempts,
    sent_at,
    last_error
FROM outbox_events
WHERE ticket_id = '<ticket_id>'
ORDER BY created_at;
```

Expected results after successful first-attempt delivery:

| Event | Status | Attempts |
|---|---|---|
| ticket.created | sent | 1 |
| ticket.resolved | sent | 1 |

## Event Payloads

### ticket.created

```json
{
    "event": "ticket.created",
    "ticket_id": "00000000-0000-4000-8000-000000000001",
    "department": null,
    "status": "open",
    "question": "I cannot access the internal HR portal."
}
```

### ticket.resolved

```json
{
    "event": "ticket.resolved",
    "ticket_id": "00000000-0000-4000-8000-000000000001",
    "requester_email": "employee@cogniflow.example",
    "question": "I cannot access the internal HR portal.",
    "resolution": "Your HR portal access has been restored.",
    "status": "resolved"
}
```

## Ticket Lifecycle

```mermaid
stateDiagram-v2
    [*] --> open
    open --> in_progress
    in_progress --> resolved
    resolved --> closed
    closed --> [*]
```

The backend validates ticket state transitions.

Tickets without a requester email can still be resolved,
but no employee notification event is created.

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

### Worker Configuration

| Parameter | Value |
|---|---|
| Maximum attempts | 5 |
| Lease duration | 60 seconds |
| Polling interval | 2 seconds |
| Database retry interval | 5 seconds |

The system retries delivery after transient failures.

Duplicate notifications remain possible if a worker
crashes after successful delivery but before recording
the result.

## Automated Tests

Run ticket and notification worker tests.

```bash
python -m pytest tests/test_tickets.py tests/test_notification_worker.py -v
```

Run the complete test suite.

```bash
python -m pytest -v
```

Run static code analysis.

```bash
python -m ruff check .
```

## Exporting Workflows

After modifying a workflow, export its JSON file
and place it in `n8n/workflows/`.

Run the sanitization script before committing.

```bash
python scripts/clean_n8n_workflows.py
```

The script removes local credential references,
workflow metadata and pinned execution data.

Review exported files manually for hardcoded secrets
before committing.

## Security and Limitations

- Webhook authentication uses a shared secret.
- Credentials are configured separately from exported workflows.
- Sensitive configuration is loaded from environment variables.
- Mailpit captures test emails locally.
- Employee email addresses are supplied by the requester.
- Production deployment requires authenticated users,
  authorization checks and verified recipient identities.
- Restrict access to the resolution form and backend APIs.
- The local development configuration should only be used
  on trusted networks.