"""Claim evidence resolution and corrections (experiment-workspace §3/§4.4).

Reading a claim's evidence re-verifies each excerpt against the stored
chunk text at request time. Corrections preserve the original value in an
append-only review row authored by the reviewer.
"""
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from dependencies import get_current_user
from services.evidence_store import verify_against_chunk
from services.supabase_client import get_supabase

router = APIRouter(prefix="/api/claims", tags=["claims"])


class ClaimEvidenceItemResponse(BaseModel):
    id: UUID
    chunk_id: UUID
    paper_id: str | None = None
    paper_title: str | None = None
    excerpt: str
    locator: dict[str, Any] = Field(default_factory=dict)
    relation: str = "supports"
    verified: bool = False


class ClaimEvidenceResponse(BaseModel):
    claim_id: UUID
    claim_text: str
    value_numeric: float | None = None
    unit: str | None = None
    condition: dict[str, Any] = Field(default_factory=dict)
    provenance: str = "extractive"
    status: str = "supported"
    evidence: list[ClaimEvidenceItemResponse] = Field(default_factory=list)


class ClaimReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["confirm", "correct", "dispute"]
    note: str | None = Field(default=None, max_length=2000)
    corrected_value: float | None = None
    corrected_unit: str | None = Field(default=None, max_length=64)


class ClaimReviewResponse(BaseModel):
    id: UUID
    claim_id: UUID
    action: str
    status_after: str
    created_at: datetime


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return [data]
    return [item for item in (data or []) if isinstance(item, dict)]


def _row(response: Any) -> dict[str, Any] | None:
    rows = _rows(response)
    return rows[0] if rows else None


async def _load_claim(supabase: Any, claim_id: UUID) -> dict[str, Any]:
    response = await (
        supabase.table("claims")
        .select("*")
        .eq("id", str(claim_id))
        .maybe_single()
        .execute()
    )
    row = _row(response)
    if row is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    return row


async def _claim_project_id(supabase: Any, claim: dict[str, Any]) -> str:
    if claim.get("project_id"):
        return str(claim["project_id"])
    question_id = claim.get("question_id")
    if question_id:
        response = await (
            supabase.table("research_questions")
            .select("project_id")
            .eq("id", str(question_id))
            .maybe_single()
            .execute()
        )
        question = _row(response)
        if question is not None and question.get("project_id"):
            return str(question["project_id"])
    raise HTTPException(status_code=404, detail="Claim not found")


@router.get("/{claim_id}/evidence", response_model=ClaimEvidenceResponse)
async def get_claim_evidence(
    claim_id: UUID,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Resolve exact supporting spans; membership required."""
    from routers.projects import _owned_project

    claim = await _load_claim(supabase, claim_id)
    project_id = await _claim_project_id(supabase, claim)
    await _owned_project(supabase, project_id, user["user_id"])

    evidence_response = await (
        supabase.table("claim_evidence")
        .select("*")
        .eq("claim_id", str(claim_id))
        .execute()
    )
    evidence_rows = _rows(evidence_response)
    chunk_ids = [str(e["chunk_id"]) for e in evidence_rows if e.get("chunk_id")]
    chunks_by_id: dict[str, dict[str, Any]] = {}
    if chunk_ids:
        chunks_response = await (
            supabase.table("evidence_chunks")
            .select("*")
            .in_("id", chunk_ids)
            .execute()
        )
        chunks_by_id = {str(c["id"]): c for c in _rows(chunks_response) if c.get("id")}

    version_ids = [
        str(e["paper_version_id"])
        for e in evidence_rows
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
    paper_ids = list(paper_by_version.values())
    title_by_paper: dict[str, str] = {}
    if paper_ids:
        papers_response = await (
            supabase.table("papers")
            .select("id,title")
            .in_("id", paper_ids)
            .execute()
        )
        title_by_paper = {
            str(p["id"]): str(p.get("title") or "")
            for p in _rows(papers_response)
            if p.get("id")
        }

    items: list[ClaimEvidenceItemResponse] = []
    for evidence in evidence_rows:
        chunk = chunks_by_id.get(str(evidence.get("chunk_id")))
        locator = evidence.get("locator") if isinstance(evidence.get("locator"), dict) else {}
        verified = False
        if chunk is not None:
            verified = verify_against_chunk(
                str(chunk.get("text") or ""),
                str(evidence.get("excerpt") or ""),
                locator if isinstance(locator, dict) else None,
            )
        paper_id = paper_by_version.get(str(evidence.get("paper_version_id") or ""))
        items.append(
            ClaimEvidenceItemResponse(
                id=UUID(str(evidence["id"])),
                chunk_id=UUID(str(evidence["chunk_id"])),
                paper_id=paper_id,
                paper_title=title_by_paper.get(paper_id or ""),
                excerpt=str(evidence.get("excerpt") or ""),
                locator=locator or {},
                relation=str(evidence.get("relation") or "supports"),
                verified=verified,
            )
        )

    raw_condition = claim.get("condition")
    condition: dict[str, Any] = raw_condition if isinstance(raw_condition, dict) else {}
    return ClaimEvidenceResponse(
        claim_id=UUID(str(claim["id"])),
        claim_text=str(claim.get("claim_text") or ""),
        value_numeric=(
            float(claim["value_numeric"]) if claim.get("value_numeric") is not None else None
        ),
        unit=claim.get("unit"),
        condition=condition,
        provenance=str(claim.get("provenance") or "extractive"),
        status=str(claim.get("status") or "supported"),
        evidence=items,
    )


@router.post(
    "/{claim_id}/reviews",
    response_model=ClaimReviewResponse,
    status_code=201,
)
async def review_claim(
    claim_id: UUID,
    body: ClaimReviewCreate,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Record a confirm/correct/dispute review; editors and owners only."""
    del request  # SlowAPI rate-limit binding requires the parameter.
    from routers.projects import _writable_project

    if body.action == "correct" and body.corrected_value is None:
        raise HTTPException(status_code=422, detail="corrected_value is required for corrections")

    claim = await _load_claim(supabase, claim_id)
    project_id = await _claim_project_id(supabase, claim)
    await _writable_project(supabase, project_id, user["user_id"])

    original_value = {
        "value": float(claim["value_numeric"]) if claim.get("value_numeric") is not None else None,
        "unit": claim.get("unit"),
    }
    corrected: dict[str, Any] | None = None
    if body.action == "correct":
        corrected = {"value": body.corrected_value, "unit": body.corrected_unit or claim.get("unit")}
    review_payload = {
        "claim_id": str(claim_id),
        "author_id": user["user_id"],
        "action": body.action,
        "note": body.note,
        "original_value": original_value,
        "corrected_value": corrected,
    }
    created = await supabase.table("claim_reviews").insert(review_payload).execute()
    review_row = _row(created)
    if review_row is None:
        raise HTTPException(status_code=500, detail="Internal error")

    status_after = {
        "confirm": "supported",
        "correct": "corrected",
        "dispute": "ambiguous",
    }[body.action]
    claim_update: dict[str, Any] = {
        "status": status_after,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if body.action == "correct":
        claim_update["value_numeric"] = body.corrected_value
        claim_update["unit"] = body.corrected_unit or claim.get("unit")
    await (
        supabase.table("claims")
        .update(claim_update)
        .eq("id", str(claim_id))
        .execute()
    )
    return ClaimReviewResponse(
        id=UUID(str(review_row["id"])),
        claim_id=claim_id,
        action=body.action,
        status_after=status_after,
        created_at=review_row.get("created_at") or datetime.now(timezone.utc),
    )
