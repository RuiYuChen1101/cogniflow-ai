from uuid import UUID

from pydantic import BaseModel


class RetrievedChunk(BaseModel):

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