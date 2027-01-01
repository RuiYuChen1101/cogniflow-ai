from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.api.auth import router as auth_router
from backend.api.documents import router as documents_router
from backend.api.feedback import router as feedback_router
from backend.api.rag import router as rag_router
from backend.api.tickets import router as tickets_router
from backend.api.workflows import router as workflows_router
from genai.llm.base import LLMProvider
from genai.llm.factory import get_llm_provider
from genai.prompts.templates import SYSTEM_PROMPT

app = FastAPI(
    title="Cogniflow AI",
    description="Enterprise GenAI and intelligent workflow automation.",
    version="0.1.0"
)
app.include_router(documents_router)
app.include_router(rag_router)
app.include_router(workflows_router)
app.include_router(tickets_router)
app.include_router(feedback_router)
app.include_router(auth_router)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    answer: str


@app.get("/")
def root():
    return {
        "application": "Cogniflow AI",
        "version": "0.1.0"
    }


@app.get("/health")
def health_check():
    return {
        "status": "ok"
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    provider: Annotated[LLMProvider, Depends(get_llm_provider)]
):
    try:
        answer = provider.generate(
            prompt=request.message,
            system_prompt=SYSTEM_PROMPT
        )

        return ChatResponse(answer=answer)

    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=503,
            detail="LLM service unavailable"
        ) from error