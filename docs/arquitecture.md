# Cogniflow AI — System Architecture

## 1. Architecture Overview

Cogniflow AI follows a modular monolithic architecture,
separating application logic, AI processing, data storage
and workflow automation.

The system is designed for local development and
reproducible deployment using Docker Compose.

## 2. System Components

```mermaid
flowchart TD
    UI[React Frontend] --> API[FastAPI Backend]

    API --> ING[Data Ingestion]
    API --> AGENT[LangGraph Agent]
    API --> TICKETS[Ticket Service]

    ING --> LC[LangChain Processing]
    LC --> EMB[Embedding Model]
    EMB --> VDB[(Qdrant)]
    ING --> DB[(PostgreSQL)]

    AGENT --> RAG[RAG Engine]
    RAG --> VDB
    AGENT --> LLM[Ollama LLM]
    AGENT --> MCP[MCP Client]
    MCP --> TOOLS[MCP Server]
    TOOLS --> TICKETS
    TICKETS --> DB

    N8N[n8n Automation] -->|Ingestion API| API
    TICKETS -->|Webhook| N8N
    N8N --> MAIL[Mailpit]
```

## 3. Architecture Layers

### Presentation Layer

- React and TypeScript
- AI chat interface
- Knowledge base management
- Support ticket management
- Basic monitoring dashboard

### Application Layer

- FastAPI REST API
- Request validation with Pydantic
- Document management
- Ticket management
- Business logic and service coordination

### GenAI Layer

- LLM provider abstraction
- Prompt management
- Document processing with LangChain
- Retrieval-Augmented Generation
- Agent orchestration with LangGraph
- Tool calling
- MCP server and client integration

### Data Layer

- PostgreSQL for structured business data
- Qdrant for vector embeddings and retrieval
- Local storage for uploaded documents

### Automation Layer

- n8n workflows
- Webhook integration
- Automated document ingestion
- Department notifications
- Local email simulation with Mailpit

## 4. Data Ingestion Pipeline

```mermaid
flowchart TD
    A[Document Input] --> B[n8n Trigger]
    B --> C[Ingestion API]
    C --> D[Validate Document]
    D --> E[Extract and Clean Text]
    E --> F[Extract Metadata]
    F --> G[Text Chunking]
    G --> H[Generate Embeddings]
    H --> I[Store in Qdrant]
    I --> J[Update PostgreSQL Status]
```

The pipeline processes enterprise documents and prepares
them for semantic retrieval.

Document identifiers connect PostgreSQL records with
their corresponding vector database entries.

## 5. Agentic RAG Workflow

```mermaid
flowchart TD
    A[User Question] --> B[Classify Question]
    B --> C[Retrieve Context]
    C --> D{Sufficient Evidence?}
    D -->|Yes| E[Generate Answer]
    D -->|No| F[Rewrite Query]
    F --> G[Retrieve Again]
    G --> H{Sufficient Evidence?}
    H -->|Yes| E
    H -->|No| I[Propose Support Ticket]
    E --> J[Evaluate Grounding]
    J -->|Pass| K[Return Answer and Sources]
    J -->|Fail| I
    I --> L{User Confirmation}
    L -->|Approved| M[Create Ticket]
    L -->|Rejected| N[End]
    M --> O[Trigger n8n Notification]
```

LangGraph manages the workflow state, conditional
routing and execution of AI components.

The system must avoid unsupported answers and escalate
unresolved requests when necessary.

## 6. Knowledge Feedback Loop

```mermaid
flowchart LR
    A[Support Ticket] --> B[Human Resolution]
    B --> C[Review and Approval]
    C --> D[Data Ingestion]
    D --> E[Updated Knowledge Base]
```

Approved support ticket resolutions can be added to
the knowledge base to improve future responses.

## 7. Deployment Architecture

The planned Docker Compose environment contains:

- Frontend
- FastAPI backend
- PostgreSQL
- Qdrant
- n8n
- Mailpit
- MCP server
- Ollama or an external LLM provider

The GenAI engine runs inside the backend application.

During development, the frontend, backend and Ollama
may run directly on the host machine.

## 8. Testing Strategy

- Unit testing with Pytest
- API and integration testing
- RAG retrieval evaluation
- Agent workflow evaluation
- Automation testing
- Docker Compose smoke testing

Mock model providers will be used for deterministic
automated tests.

## 9. CI/CD Strategy

```mermaid
flowchart TD
    A[Git Push or Pull Request] --> B[Lint and Type Check]
    B --> C[Automated Tests]
    C --> D[Docker Build]
    D --> E[Smoke Test]
    E --> F[Container Registry]
    F --> G[GitHub Release]
```

GitHub Actions will automate code validation, testing,
container builds and release delivery.

Cloud deployment is optional and is not required
for the initial release.

## 10. Design Principles

- Modularity
- Separation of concerns
- Reproducibility
- Testabilityº1
- Security by design
- Human-in-the-loop
- Evidence-based AI responses
- Local-first deployment

## 11. Architecture Status

This document describes the proposed architecture.

Implementation details will be refined throughout
the development process.
