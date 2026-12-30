from threading import Lock
from typing import Annotated, Literal
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from psycopg import Error as PsycopgError
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool, model_validator
from qdrant_client.http.exceptions import (
    ResponseHandlingException,
    UnexpectedResponse,
)
from sqlalchemy.exc import SQLAlchemyError

from backend.db.checkpoints import open_checkpointer
from backend.services.rag_service import RAGResult
from backend.workflows.support_workflow import build_workflow

router = APIRouter(
    prefix="/api/workflows",
    tags=["Workflows"]
)


resume_lock = Lock()


def get_workflow():

    try:

        with open_checkpointer() as saver:

            # Build Workflow
            yield build_workflow(
                checkpointer=saver
            )

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Ticket database unavailable"
        ) from error
    
    except PsycopgError as error:

        raise HTTPException(
            status_code=503,
            detail="Checkpoint database unavailable"
        ) from error


WorkflowDep = Annotated[
    CompiledStateGraph,
    Depends(get_workflow)
]


# Request models
class WorkflowRequest(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )

    question: str = Field(
        min_length=1,
        max_length=2000
    )

    department: str | None = Field(
        default= None,
        min_length=1,
        max_length=100
    )

    top_k: int = Field(
        default=3,
        ge=1,
        le=10
    )


class ResumeRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    approved: StrictBool

    requester_email: EmailStr | None = Field(
        default=None,
        max_length=254,
    )

    @model_validator(mode="after")
    def validate_requester_email(self):

        if self.approved and self.requester_email is None:
            raise ValueError(
                "Requester email is required when approving human support"
            )

        return self


# Response model
class WorkflowResponse(RAGResult):

    thread_id: UUID

    status: Literal[
        "answered",
        "waiting_confirmation",
        "ticket_requested",
        "declined"
    ]

    ticket_id: UUID | None = None
    
    confirmation_message: str | None = None


# Convert LangGraph result into API response
def build_response(
    thread_id: UUID,
    result: dict
) -> WorkflowResponse:

    interrupts = result.get("__interrupt__")

    return WorkflowResponse(
        thread_id=thread_id,

        # RAGResult format
        answer=result["answer"],
        answerable=result["answerable"],
        sources=result["sources"],

        ticket_id=result.get("ticket_id"),
        
        status=(
            "waiting_confirmation"
            if interrupts
            else result["status"]
        ),

        confirmation_message=(
            interrupts[0].value["question"]
            if interrupts
            else None
        )
    )


# Start workflow
@router.post("", response_model=WorkflowResponse)
def start_workflow(request: WorkflowRequest, workflow: WorkflowDep):

    thread_id = uuid4()

    config = {
        "configurable": {
            "thread_id": str(thread_id)
        }
    }

    try:

        result = workflow.invoke(
            
            #Entire Input JSON to PyDict
            request.model_dump(),
            config=config
        )

    except httpx.TimeoutException as error:

        raise HTTPException(
            status_code=504,
            detail="AI service timeout"
        ) from error

    except (httpx.HTTPError, ValueError) as error:

        raise HTTPException(
            status_code=502,
            detail="RAG request failed"
        ) from error

    except (
        SQLAlchemyError,
        ResponseHandlingException,
        UnexpectedResponse
    ) as error:

        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        ) from error

    return build_response(thread_id, result)


# Resume workflow
@router.post("/{thread_id}/resume", response_model=WorkflowResponse)
def resume_workflow(
    thread_id: UUID,
    request: ResumeRequest,
    workflow: WorkflowDep
):

    config = {
        "configurable": {
            "thread_id": str(thread_id)
        }
    }

    with resume_lock:

        snapshot = workflow.get_state(config)

        if not snapshot.values:

            raise HTTPException(
                status_code=404,
                detail="Workflow not found"
            )

        if "confirm" not in snapshot.next:

            raise HTTPException(
                status_code=409,
                detail="Workflow is not waiting for confirmation"
            )

        result = workflow.invoke(
            Command(resume=request.model_dump(mode="json")),
            config=config
        )

    return build_response(thread_id, result)