"""Research questions: the saved unit of project work (experiment-workspace §3/§6).

A question records a decision, an optional baseline, target metric, dataset,
and constraints (unknowns stay null). Role policy matches the rest of the
project API: owners manage membership/deletion, editors and owners manage
research content, viewers read. The detail response carries evidence and
decision collections that later phases populate; until then they are
honestly empty.
"""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from dependencies import get_current_user
from services.supabase_client import get_supabase

router = APIRouter(prefix="/api", tags=["research questions"])

QuestionStatus = Literal["open", "decided", "archived"]
_MAX_CONSTRAINT_KEYS = 24
_MAX_CONSTRAINT_KEY_LENGTH = 64
_MAX_CONSTRAINT_VALUE_LENGTH = 500


class TargetMetric(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=128)
    scale: str = Field(..., min_length=1, max_length=64)
    direction: Literal["higher", "lower"] = "higher"


class QuestionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision_text: str = Field(..., min_length=1, max_length=2000)
    baseline: str | None = Field(default=None, max_length=500)
    target_metric: TargetMetric | None = None
    dataset: str | None = Field(default=None, max_length=500)
    constraints: dict[str, str | float | bool | None] = Field(default_factory=dict)

    @field_validator("constraints")
    @classmethod
    def _validate_constraints(
        cls, value: dict[str, str | float | bool | None]
    ) -> dict[str, str | float | bool | None]:
        if len(value) > _MAX_CONSTRAINT_KEYS:
            raise ValueError(f"At most {_MAX_CONSTRAINT_KEYS} constraints are allowed")
        for key, item in value.items():
            if not key or len(key) > _MAX_CONSTRAINT_KEY_LENGTH:
                raise ValueError("Constraint keys must be 1-64 characters")
            if isinstance(item, str) and len(item) > _MAX_CONSTRAINT_VALUE_LENGTH:
                raise ValueError("Constraint values must be at most 500 characters")
        return value


class QuestionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision_text: str | None = Field(default=None, min_length=1, max_length=2000)
    baseline: str | None = Field(default=None, max_length=500)
    target_metric: TargetMetric | None = None
    dataset: str | None = Field(default=None, max_length=500)
    constraints: dict[str, str | float | bool | None] | None = None
    status: QuestionStatus | None = None

    @field_validator("constraints")
    @classmethod
    def _validate_constraints(
        cls, value: dict[str, str | float | bool | None] | None
    ) -> dict[str, str | float | bool | None] | None:
        if value is None:
            return None
        return QuestionCreate._validate_constraints(value)  # noqa: SLF001


class ResearchQuestionResponse(BaseModel):
    id: UUID
    project_id: UUID
    created_by: UUID
    decision_text: str
    baseline: str | None = None
    target_metric: TargetMetric | None = None
    dataset: str | None = None
    constraints: dict[str, Any] = Field(default_factory=dict)
    status: QuestionStatus = "open"
    created_at: datetime
    updated_at: datetime


class QuestionDetailResponse(BaseModel):
    question: ResearchQuestionResponse
    project_source_count: int = 0
    # Populated by the evidence-comparison and experiment-decisions phases.
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    decisions: list[dict[str, Any]] = Field(default_factory=list)
    open_gaps: list[str] = Field(default_factory=list)


def _row(response: Any) -> dict[str, Any] | None:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    return None


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return [data]
    return [item for item in (data or []) if isinstance(item, dict)]


async def _load_question(supabase: Any, question_id: UUID) -> dict[str, Any]:
    response = await (
        supabase.table("research_questions")
        .select("*")
        .eq("id", str(question_id))
        .maybe_single()
        .execute()
    )
    row = _row(response)
    if row is None:
        raise HTTPException(status_code=404, detail="Question not found")
    return row


@router.post(
    "/projects/{project_id}/questions",
    response_model=ResearchQuestionResponse,
    status_code=201,
)
async def create_question(
    project_id: UUID,
    body: QuestionCreate,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Create a question; editors and owners only."""
    del request  # SlowAPI rate-limit binding requires the parameter.
    from routers.projects import _writable_project

    await _writable_project(supabase, str(project_id), user["user_id"])
    payload: dict[str, Any] = {
        "project_id": str(project_id),
        "created_by": user["user_id"],
        "decision_text": body.decision_text,
        "baseline": body.baseline,
        "target_metric": body.target_metric.model_dump() if body.target_metric else None,
        "dataset": body.dataset,
        "constraints": body.constraints,
        "status": "open",
    }
    try:
        response = await supabase.table("research_questions").insert(payload).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="Internal error") from None
    created = _row(response)
    if created is None:
        raise HTTPException(status_code=500, detail="Internal error")
    return ResearchQuestionResponse.model_validate(created)


@router.get(
    "/projects/{project_id}/questions",
    response_model=list[ResearchQuestionResponse],
)
async def list_questions(
    project_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """List a project's questions; members only. Archived excluded by default view."""
    from routers.projects import _owned_project

    await _owned_project(supabase, str(project_id), user["user_id"])
    response = await (
        supabase.table("research_questions")
        .select("*")
        .eq("project_id", str(project_id))
        .order("created_at", desc=True)
        .execute()
    )
    return [ResearchQuestionResponse.model_validate(r) for r in _rows(response)]


@router.get("/questions/{question_id}", response_model=QuestionDetailResponse)
async def get_question(
    question_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Return a question with its current evidence, decisions and open gaps."""
    from routers.projects import _owned_project

    row = await _load_question(supabase, question_id)
    await _owned_project(supabase, str(row["project_id"]), user["user_id"])
    sources = await (
        supabase.table("project_sources")
        .select("id")
        .eq("project_id", str(row["project_id"]))
        .execute()
    )
    return QuestionDetailResponse(
        question=ResearchQuestionResponse.model_validate(row),
        project_source_count=len(_rows(sources)),
    )


@router.patch("/questions/{question_id}", response_model=ResearchQuestionResponse)
async def update_question(
    question_id: UUID,
    body: QuestionUpdate,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Update a question; editors and owners only."""
    del request  # SlowAPI rate-limit binding requires the parameter.
    from routers.projects import _writable_project

    row = await _load_question(supabase, question_id)
    await _writable_project(supabase, str(row["project_id"]), user["user_id"])
    payload: dict[str, Any] = {}
    updates = body.model_dump(exclude_unset=True)
    for key, value in updates.items():
        payload[key] = value.model_dump() if isinstance(value, TargetMetric) else value
    if not payload:
        return ResearchQuestionResponse.model_validate(row)
    payload["updated_at"] = datetime.now().astimezone().isoformat()
    response = await (
        supabase.table("research_questions")
        .update(payload)
        .eq("id", str(question_id))
        .execute()
    )
    updated = _row(response)
    if updated is None:
        raise HTTPException(status_code=500, detail="Internal error")
    return ResearchQuestionResponse.model_validate(updated)
