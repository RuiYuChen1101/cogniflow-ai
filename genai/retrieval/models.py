from typing import Self
from uuid import UUID

from pydantic import BaseModel, model_validator


class 	RetrievedChunk(BaseModel):

    point_id: str
    document_id: UUID
    filename: str
    department: str
    page: int | None = None
    section: str | None = None
    chunk_index: int
    start_index: int
    text: str
    score: float


class RetrievedKnowledge(BaseModel):

    point_id: str
    knowledge_id: UUID
    source_ticket_id: UUID
    question: str
    solution: str
    department: str | None = None
    score: float

    @model_validator(mode="after")
    def validate_knowledge(self) -> Self:

        if UUID(self.point_id) != self.knowledge_id:
            raise ValueError("Point ID must match knowledge ID")

        if not self.question.strip() or not self.solution.strip():
            raise ValueError("Question and solution cannot be empty")

        return self


RetrievedSource = RetrievedChunk | RetrievedKnowledge