from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EvaluationDocument(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    source_id: str = Field(
        pattern=r"^[a-z0-9_]+$",
    )
    title: str = Field(
        min_length=1,
        max_length=200,
    )
    content: str = Field(
        min_length=1,
    )


class EvaluationCase(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    case_id: str = Field(
        pattern=r"^[a-z0-9_]+$",
    )
    language: Literal["en", "pt"]
    query: str = Field(
        min_length=1,
        max_length=500,
    )
    expected_source_ids: list[str]
    expected_evidence: list[str] = Field(
        default_factory=list,
    )
    answerable: bool
    reference_answer: str | None = None


class EvaluationDataset(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    documents: list[EvaluationDocument]
    cases: list[EvaluationCase]