"""Experiment plans, result imports, decisions and demo seeding (§5/§6).

Plans freeze a selected claim with its exact evidence; imports are scored
by deterministic evaluation; decisions are append-only human records.
Editors/owners write, members read — the same project role policy as the
rest of the workspace. Hosted execution stays disabled.
"""
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from dependencies import get_current_user
from services.demo_fixture import seed_demo
from services.experiments import (
    PlanCriteria,
    PlanStep,
    build_plan_snapshot,
    evaluate_import,
    import_hash,
    render_plan_markdown,
    validate_criteria,
)
from services.supabase_client import get_supabase

router = APIRouter(prefix="/api", tags=["experiments"])


class PlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID
    mode: Literal["exact", "proxy"] = "exact"
    criteria: PlanCriteria
    dataset_revision: str | None = Field(default=None, max_length=500)
    deviations: list[str] = Field(default_factory=list, max_length=20)
    steps: list[PlanStep] | None = Field(default=None, max_length=20)
    unknowns: list[str] = Field(default_factory=list, max_length=20)


class DecisionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal["adopt", "defer", "reject", "inconclusive"]
    reason: str = Field(..., min_length=1, max_length=4000)
    plan_id: UUID | None = None
    result_id: UUID | None = None


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return [data]
    return [item for item in (data or []) if isinstance(item, dict)]


def _row(response: Any) -> dict[str, Any] | None:
    rows = _rows(response)
    return rows[0] if rows else None


async def _load_question(supabase: Any, question_id: UUID) -> dict[str, Any]:
    from routers.questions import _load_question as load_question

    return await load_question(supabase, question_id)


async def _claim_evidence_bundle(
    supabase: Any, claim_id: str
) -> list[dict[str, Any]]:
    evidence_response = await (
        supabase.table("claim_evidence")
        .select("*")
        .eq("claim_id", claim_id)
        .execute()
    )
    bundle: list[dict[str, Any]] = []
    for item in _rows(evidence_response):
        bundle.append(
            {
                "chunk_id": str(item.get("chunk_id") or ""),
                "excerpt": str(item.get("excerpt") or ""),
                "locator": item.get("locator") or {},
                "relation": str(item.get("relation") or "supports"),
                "paper_version_id": (
                    str(item["paper_version_id"]) if item.get("paper_version_id") else None
                ),
            }
        )
    return bundle


@router.post("/projects/{project_id}/demo", status_code=201)
async def create_demo(
    project_id: UUID,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Seed the clearly-labelled synthetic demo into a writable project."""
    del request
    from routers.projects import _writable_project

    await _writable_project(supabase, str(project_id), user["user_id"])
    try:
        return await seed_demo(supabase, project_id=str(project_id), user_id=user["user_id"])
    except Exception:
        raise HTTPException(status_code=500, detail="Demo seeding failed") from None


@router.post("/questions/{question_id}/plans", status_code=201)
async def create_plan(
    question_id: UUID,
    body: PlanCreate,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Freeze a new plan revision from one selected claim."""
    del request
    from routers.projects import _writable_project

    try:
        validate_criteria(body.criteria.as_dict())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    question = await _load_question(supabase, question_id)
    await _writable_project(supabase, str(question["project_id"]), user["user_id"])

    claim_response = await (
        supabase.table("claims")
        .select("*")
        .eq("id", str(body.claim_id))
        .maybe_single()
        .execute()
    )
    claim = _row(claim_response)
    if claim is None or str(claim.get("question_id")) != str(question_id):
        raise HTTPException(status_code=404, detail="Claim not found for this question")

    existing_response = await (
        supabase.table("experiment_plans")
        .select("revision_no")
        .eq("question_id", str(question_id))
        .order("revision_no", desc=True)
        .limit(1)
        .execute()
    )
    existing_rows = _rows(existing_response)
    revision_no = int(existing_rows[0]["revision_no"]) + 1 if existing_rows else 1

    evidence = await _claim_evidence_bundle(supabase, str(body.claim_id))
    snapshot = build_plan_snapshot(
        question=question,
        claim=claim,
        evidence=evidence,
        plan_revision=f"plan-v{revision_no}",
        mode=body.mode,
        criteria=body.criteria,
        dataset_revision=body.dataset_revision,
        deviations=body.deviations,
        steps=body.steps,
        extra_unknowns=body.unknowns,
    )
    try:
        created = await supabase.table("experiment_plans").insert(
            {
                "question_id": str(question_id),
                "claim_id": str(body.claim_id),
                "revision_no": revision_no,
                "plan_revision": snapshot["plan_revision"],
                "frozen_snapshot": snapshot,
                "mode": body.mode,
                "criteria": snapshot["criteria"],
                "created_by": user["user_id"],
            }
        ).execute()
    except Exception as exc:
        if "duplicate key" in str(exc).lower() or "unique" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Plan revision conflict; retry") from exc
        raise HTTPException(status_code=500, detail="Internal error") from exc
    plan_row = _row(created)
    if plan_row is None:
        raise HTTPException(status_code=500, detail="Internal error")
    return plan_row


@router.get("/questions/{question_id}/plans")
async def list_plans(
    question_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    from routers.projects import _owned_project

    question = await _load_question(supabase, question_id)
    await _owned_project(supabase, str(question["project_id"]), user["user_id"])
    response = await (
        supabase.table("experiment_plans")
        .select("*")
        .eq("question_id", str(question_id))
        .order("revision_no", desc=True)
        .execute()
    )
    return _rows(response)


async def _load_plan(supabase: Any, plan_id: UUID) -> dict[str, Any]:
    response = await (
        supabase.table("experiment_plans")
        .select("*")
        .eq("id", str(plan_id))
        .maybe_single()
        .execute()
    )
    row = _row(response)
    if row is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return row


@router.get("/plans/{plan_id}/export")
async def export_plan(
    plan_id: UUID,
    export_format: Literal["json", "md"] = Query(default="json", alias="format"),
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Export the exact frozen revision as JSON manifest or Markdown report."""
    from routers.projects import _owned_project

    plan = await _load_plan(supabase, plan_id)
    question = await _load_question(supabase, UUID(str(plan["question_id"])))
    await _owned_project(supabase, str(question["project_id"]), user["user_id"])
    snapshot = plan.get("frozen_snapshot") or {}
    if export_format == "json":
        return JSONResponse(content=snapshot)

    results_response = await (
        supabase.table("experiment_results")
        .select("*")
        .eq("plan_id", str(plan_id))
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    latest_result = _row(results_response)
    decisions_response = await (
        supabase.table("decisions")
        .select("*")
        .eq("plan_id", str(plan_id))
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    latest_decision = _row(decisions_response)
    markdown = render_plan_markdown(
        snapshot,
        evaluation=latest_result.get("evaluation") if latest_result else None,
        decision=latest_decision,
    )
    return PlainTextResponse(
        markdown,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="zenith-plan-{plan_id}.md"'
        },
    )


@router.post("/plans/{plan_id}/results", status_code=201)
async def import_result(
    plan_id: UUID,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Validate and score one measurement import against the frozen plan."""
    from routers.projects import _writable_project

    plan = await _load_plan(supabase, plan_id)
    question = await _load_question(supabase, UUID(str(plan["question_id"])))
    await _writable_project(supabase, str(question["project_id"]), user["user_id"])

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid JSON body") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Result import must be a JSON object")

    snapshot = plan.get("frozen_snapshot") or {}
    try:
        evaluation = evaluate_import(snapshot, payload)
    except ValueError as exc:
        detail = (
            "Invalid result import payload"
            if str(exc) == "invalid_result_import"
            else str(exc)
        )
        raise HTTPException(status_code=422, detail=detail) from exc

    digest = import_hash(payload)
    existing = await (
        supabase.table("experiment_results")
        .select("id")
        .eq("plan_id", str(plan_id))
        .eq("import_hash", digest)
        .maybe_single()
        .execute()
    )
    if _row(existing) is not None:
        raise HTTPException(status_code=409, detail="Duplicate import for this plan")

    mode = str(evaluation.get("mode") or plan.get("mode") or "exact")
    created = await supabase.table("experiment_results").insert(
        {
            "plan_id": str(plan_id),
            "question_id": str(plan["question_id"]),
            "import_hash": digest,
            "payload": payload,
            "evaluation": evaluation,
            "mode": mode,
            "created_by": user["user_id"],
        }
    ).execute()
    result_row = _row(created)
    if result_row is None:
        raise HTTPException(status_code=500, detail="Internal error")
    return {
        "id": result_row["id"],
        "plan_id": str(plan_id),
        "import_hash": digest,
        "mode": mode,
        "evaluation": evaluation,
        "created_at": result_row.get("created_at"),
    }


@router.post("/questions/{question_id}/decisions", status_code=201)
async def create_decision(
    question_id: UUID,
    body: DecisionCreate,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Record an append-only human decision for a question."""
    del request
    from routers.projects import _writable_project

    question = await _load_question(supabase, question_id)
    await _writable_project(supabase, str(question["project_id"]), user["user_id"])

    if body.plan_id is not None:
        plan = await _load_plan(supabase, body.plan_id)
        if str(plan.get("question_id")) != str(question_id):
            raise HTTPException(status_code=404, detail="Plan not found for this question")
    if body.result_id is not None:
        result_response = await (
            supabase.table("experiment_results")
            .select("*")
            .eq("id", str(body.result_id))
            .maybe_single()
            .execute()
        )
        result_row = _row(result_response)
        if result_row is None or str(result_row.get("question_id")) != str(question_id):
            raise HTTPException(status_code=404, detail="Result not found for this question")

    created = await supabase.table("decisions").insert(
        {
            "question_id": str(question_id),
            "plan_id": str(body.plan_id) if body.plan_id else None,
            "result_id": str(body.result_id) if body.result_id else None,
            "verdict": body.verdict,
            "reason": body.reason,
            "author_id": user["user_id"],
        }
    ).execute()
    decision_row = _row(created)
    if decision_row is None:
        raise HTTPException(status_code=500, detail="Internal error")

    if body.verdict != "defer":
        await (
            supabase.table("research_questions")
            .update(
                {
                    "status": "decided",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            .eq("id", str(question_id))
            .execute()
        )
    return decision_row
