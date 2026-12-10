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
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from dependencies import get_current_user
from services.run_store import run_store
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


class ClaimSummary(BaseModel):
    id: UUID
    claim_text: str
    value_numeric: float | None = None
    unit: str | None = None
    condition: dict[str, Any] = Field(default_factory=dict)
    provenance: str = "extractive"
    status: str = "supported"
    paper_id: str | None = None
    chunk_id: str | None = None
    created_at: datetime


class LatestInvestigationRun(BaseModel):
    run_id: str
    status: str
    stop_reason: str | None = None
    gaps: list[str] = Field(default_factory=list)
    result: dict[str, Any] | None = None


class QuestionDetailResponse(BaseModel):
    question: ResearchQuestionResponse
    project_source_count: int = 0
    # Claims persisted by investigations (replaces the Phase-2 placeholder).
    claims: list[ClaimSummary] = Field(default_factory=list)
    latest_investigation_run: LatestInvestigationRun | None = None
    # Populated by the experiment-decisions phase.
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
    """Return a question with its claims, latest investigation, and gaps."""
    from routers.projects import _owned_project

    row = await _load_question(supabase, question_id)
    await _owned_project(supabase, str(row["project_id"]), user["user_id"])
    sources = await (
        supabase.table("project_sources")
        .select("id")
        .eq("project_id", str(row["project_id"]))
        .execute()
    )

    claims_response = await (
        supabase.table("claims")
        .select("*")
        .eq("question_id", str(question_id))
        .order("created_at", desc=True)
        .limit(50)
        .execute()
    )
    claim_rows = _rows(claims_response)
    paper_by_claim: dict[str, str | None] = {}
    chunk_by_claim: dict[str, str | None] = {}
    if claim_rows:
        claim_ids = [str(c["id"]) for c in claim_rows if c.get("id")]
        evidence_response = await (
            supabase.table("claim_evidence")
            .select("claim_id,chunk_id,paper_version_id")
            .in_("claim_id", claim_ids)
            .execute()
        )
        first_evidence: dict[str, dict[str, Any]] = {}
        for item in _rows(evidence_response):
            first_evidence.setdefault(str(item.get("claim_id")), item)
        version_ids = [
            str(e["paper_version_id"])
            for e in first_evidence.values()
            if e.get("paper_version_id")
        ]
        paper_by_version: dict[str, str] = {}
        if version_ids:
            versions_response = await (
                supabase.table("paper_versions")
                .select("id,paper_id")
                .in_("id", version_ids)
                .execute()
            )
            paper_by_version = {
                str(v["id"]): str(v["paper_id"])
                for v in _rows(versions_response)
                if v.get("id") and v.get("paper_id")
            }
        for claim_id, evidence in first_evidence.items():
            chunk_by_claim[claim_id] = (
                str(evidence["chunk_id"]) if evidence.get("chunk_id") else None
            )
            version_id = evidence.get("paper_version_id")
            paper_by_claim[claim_id] = (
                paper_by_version.get(str(version_id)) if version_id else None
            )

    claims: list[ClaimSummary] = []
    for c in claim_rows:
        if not c.get("id"):
            continue
        raw_condition = c.get("condition")
        condition: dict[str, Any] = raw_condition if isinstance(raw_condition, dict) else {}
        claims.append(
            ClaimSummary(
                id=UUID(str(c["id"])),
                claim_text=str(c.get("claim_text") or ""),
                value_numeric=float(c["value_numeric"]) if c.get("value_numeric") is not None else None,
                unit=c.get("unit"),
                condition=condition,
                provenance=str(c.get("provenance") or "extractive"),
                status=str(c.get("status") or "supported"),
                paper_id=paper_by_claim.get(str(c.get("id"))),
                chunk_id=chunk_by_claim.get(str(c.get("id"))),
                created_at=c["created_at"],
            )
        )

    latest_run: LatestInvestigationRun | None = None
    runs_response = await (
        supabase.table("research_runs")
        .select("id,status,task,input_snapshot,results,terminal_reason,created_at")
        .eq("task", "question_investigation")
        .order("created_at", desc=True)
        .limit(20)
        .execute()
    )
    for run_row in _rows(runs_response):
        snapshot = run_row.get("input_snapshot")
        if not isinstance(snapshot, dict) or str(snapshot.get("question_id")) != str(question_id):
            continue
        raw_result = run_row.get("results")
        result_payload: dict[str, Any] | None = None
        if isinstance(raw_result, list) and raw_result and isinstance(raw_result[0], dict):
            result_payload = raw_result[0]
        latest_run = LatestInvestigationRun(
            run_id=str(run_row["id"]),
            status=str(run_row.get("status") or "pending"),
            stop_reason=(
                str(result_payload.get("stop_reason"))
                if result_payload and result_payload.get("stop_reason")
                else None
            ),
            gaps=(
                [str(g) for g in result_payload.get("gaps") or []]
                if result_payload
                else []
            ),
            result=result_payload,
        )
        break

    decisions_response = await (
        supabase.table("decisions")
        .select("*")
        .eq("question_id", str(question_id))
        .order("created_at", desc=True)
        .limit(20)
        .execute()
    )
    decision_rows = _rows(decisions_response)

    return QuestionDetailResponse(
        question=ResearchQuestionResponse.model_validate(row),
        project_source_count=len(_rows(sources)),
        claims=claims,
        latest_investigation_run=latest_run,
        evidence=[c.model_dump(mode="json") for c in claims],
        decisions=decision_rows,
        open_gaps=latest_run.gaps if latest_run else [],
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


class QuestionRunResponse(BaseModel):
    run_id: str
    status: str


@router.post("/questions/{question_id}/runs", response_model=QuestionRunResponse, status_code=202)
async def create_question_run(
    question_id: UUID,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Queue a bounded investigation of this question's project sources."""
    del request  # SlowAPI rate-limit binding requires the parameter.
    from routers.projects import _writable_project

    row = await _load_question(supabase, question_id)
    await _writable_project(supabase, str(row["project_id"]), user["user_id"])

    run_id = str(uuid4())
    try:
        state = await run_store.create(
            run_id,
            str(row.get("decision_text") or ""),
            model=None,
            user_id=user["user_id"],
            idempotency_key=idempotency_key,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=409, detail="Idempotency key reused for a different request"
        ) from exc
    if state.run_id == run_id:
        await (
            supabase.table("research_runs")
            .update(
                {
                    "task": "question_investigation",
                    "input_snapshot": {
                        "task": "question_investigation",
                        "question_id": str(question_id),
                        "project_id": str(row["project_id"]),
                    },
                }
            )
            .eq("id", state.run_id)
            .execute()
        )
        if not state.started:
            from services.job_queue import enqueue

            await enqueue(state.run_id)
    return QuestionRunResponse(run_id=state.run_id, status=state.status)
