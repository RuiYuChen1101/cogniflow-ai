from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError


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


class KnowledgeExtraction(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    reusable: bool = Field(
        description="True only for a safe, reusable solution."
    )

    question: str = Field(
        max_length=2000,
        description="Generalized question, or an empty string if rejected."
    )

    solution: str = Field(
        max_length=5000,
        description="Generalized solution, or an empty string if rejected."
    )

    @model_validator(mode="after")
    def validate_content(self) -> Self:
        if self.reusable:
            if not self.question or not self.solution:
                raise ValueError(
                    "Reusable knowledge requires both fields."
                )

        elif self.question or self.solution:
            raise PydanticCustomError(
                "rejected_with_content",
                "Rejected knowledge must have empty fields.",
            )

        return self