from typing import Literal

from pydantic import BaseModel


class EvaluationFailure(BaseModel):
    question_id: str
    question: str
    answer: str
    error_types: list[str]
    reason: str
    document_ids: list[str]


class EvaluationRun(BaseModel):
    run: str
    split: Literal["dev", "test"]
    model: str
    embedding_model: str
    sample_count: int
    concurrency: int
    completed_at: str
    configuration_sha256: str
    metrics: dict[str, float | int | None]
    failures: list[EvaluationFailure]


class EvaluationDashboard(BaseModel):
    state: Literal["pending", "ready"]
    human_reviewed: bool = False
    runs: list[EvaluationRun]
