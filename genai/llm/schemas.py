from pydantic import BaseModel, ConfigDict, Field


class RAGGeneration(BaseModel):

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(
        min_length=1,
        description="Answer based only on the provided context."
    )

    answerable: bool = Field(
        description="Whether the context contains enough information to answer."
    )

    citations: list[int] = Field(
        description="List of supporting source numbers, starting from 1."
    )