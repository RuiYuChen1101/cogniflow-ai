import logging
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from qdrant_client.http.exceptions import (
    ResponseHandlingException,
    UnexpectedResponse,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.services.rag_service import RAGResult, generate_rag_answer
from genai.llm.base import LLMProvider
from genai.llm.factory import get_llm_provider

logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/rag",
    tags=["RAG"]
)


class RAGRequest(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )

    question: str = Field(
        min_length=1,
        max_length=2000
    )

    department: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    top_k: int = Field(
        default=3,
        ge=1,
        le=10
    )


@router.post("", response_model=RAGResult)
def ask_question(
    request: RAGRequest,
    db: Annotated[Session, Depends(get_db)],
    provider: Annotated[LLMProvider, Depends(get_llm_provider)]
) -> RAGResult:

    try:
        return generate_rag_answer(
            db=db,
            provider=provider,
            question=request.question,
            department=request.department,
            top_k=request.top_k
        )

    except httpx.TimeoutException as error:
        logger.exception("AI service timeout")

        raise HTTPException(
            status_code=504,
            detail="AI service timeout"
        ) from error

    except httpx.HTTPError as error:
        logger.exception("AI service unavailable")

        raise HTTPException(
            status_code=502,
            detail="AI service unavailable"
        ) from error

    except (ResponseHandlingException, UnexpectedResponse) as error:
        logger.exception("Vector database error")

        raise HTTPException(
            status_code=503,
            detail="Vector database unavailable"
        ) from error

    except SQLAlchemyError as error:
        logger.exception("Database error")

        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        ) from error

    except ValueError as error:
        logger.exception("Invalid RAG response")

        raise HTTPException(
            status_code=502,
            detail="Invalid RAG response"
        ) from error