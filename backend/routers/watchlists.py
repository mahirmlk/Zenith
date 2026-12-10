"""Watchlists / topic monitoring (update.md §12, §15).

In-app alerts only (no email until consent/unsubscribe infra exists).
Cadence daily|weekly; dedupe by (watch_id, paper_id) via seen set.
Decision-linked matches (experiment-workspace §6/§7) live on
`matches_router`: ingestion records one match per meaningful change and
the owner dismisses or reopens it for review — decisions are never
rewritten by new evidence.
"""
import logging
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from dependencies import get_current_user
from services.supabase_client import get_supabase
from services.semantic_scholar import validate_watch_target
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/watchlists", tags=["watchlists"])


class WatchCreate(BaseModel):
    query: str = Field(default="", max_length=500)
    target_type: Literal["topic", "author", "citation", "benchmark"] = "topic"
    target_id: Optional[str] = Field(default=None, min_length=1, max_length=200)
    project_id: Optional[str] = None
    cadence: str = Field(default="daily", pattern="^(daily|weekly)$")


class WatchUpdate(BaseModel):
    enabled: Optional[bool] = None
    cadence: Optional[str] = Field(default=None, pattern="^(daily|weekly)$")


@router.post("")
async def create_watch(
    body: WatchCreate,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    target_label = body.query.strip()
    if body.target_type == "topic":
        if not target_label:
            raise HTTPException(status_code=422, detail="Enter a topic to watch")
        if body.target_id:
            raise HTTPException(status_code=422, detail="Topic watchlists do not accept a target ID")
    elif body.target_type == "benchmark":
        if not body.target_id:
            raise HTTPException(status_code=422, detail="Enter an HF namespace/dataset ID")
        if body.query and body.query != body.target_id:
            raise HTTPException(status_code=422, detail="Benchmark query must exactly match its target ID")
        try:
            from services.benchmark_monitor import BenchmarkProviderError, validate_hf_benchmark_dataset

            target_label = await validate_hf_benchmark_dataset(body.target_id)
        except BenchmarkProviderError as exc:
            raise HTTPException(status_code=422, detail="Dataset must be a public, ungated official benchmark") from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(status_code=422, detail="Hugging Face dataset was not found") from exc
            raise HTTPException(status_code=503, detail="Hugging Face could not validate this benchmark") from exc
        except Exception as exc:
            logger.warning("Hugging Face benchmark validation failed: %s", exc)
            raise HTTPException(status_code=503, detail="Hugging Face could not validate this benchmark") from exc
    else:
        if not body.target_id:
            raise HTTPException(status_code=422, detail="Enter a Semantic Scholar ID")
    if body.project_id:
        # H5: project must be owned by (or shared with) the caller.
        proj = await (
            supabase.table("projects")
            .select("owner_id")
            .eq("id", body.project_id)
            .is_("deleted_at", "null")
            .maybe_single()
            .execute()
        )
        if not proj.data:
            raise HTTPException(status_code=404, detail="Project not found")
        if proj.data.get("owner_id") != user["user_id"]:
            members = await supabase.table("project_members").select("user_id").eq("project_id", body.project_id).eq("user_id", user["user_id"]).execute()
            if not (members.data or []):
                raise HTTPException(status_code=404, detail="Project not found")
    if body.target_type not in {"topic", "benchmark"}:
        try:
            target_label = await validate_watch_target(body.target_type, body.target_id or "")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(status_code=422, detail="Semantic Scholar target was not found") from exc
            raise HTTPException(status_code=503, detail="Semantic Scholar could not validate this target") from exc
        except Exception as exc:
            logger.warning("Semantic Scholar target validation failed: %s", exc)
            raise HTTPException(status_code=503, detail="Semantic Scholar could not validate this target") from exc
    try:
        resp = await supabase.table("watchlists").insert({
            "user_id": user["user_id"], "query": target_label,
            "target_type": body.target_type, "target_id": body.target_id,
            "project_id": body.project_id, "cadence": body.cadence,
        }).execute()
        return resp.data
    except Exception:
        logger.exception("create_watch failed")
        raise HTTPException(status_code=500, detail="Internal error")


@router.get("")
async def list_watches(
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    try:
        resp = await supabase.table("watchlists").select("*").eq("user_id", user["user_id"]).execute()
        return resp.data or []
    except Exception:
        logger.exception("list_watches failed")
        raise HTTPException(status_code=500, detail="Internal error")


@router.patch("/{watch_id}")
async def update_watch(
    watch_id: str,
    body: WatchUpdate,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        resp = await supabase.table("watchlists").update(patch).eq("id", watch_id).eq("user_id", user["user_id"]).execute()
        if not resp.data:
            raise HTTPException(status_code=404, detail="Watchlist not found")
        return resp.data
    except HTTPException:
        raise
    except Exception:
        logger.exception("update_watch failed")
        raise HTTPException(status_code=500, detail="Internal error")


@router.delete("/{watch_id}")
async def delete_watch(
    watch_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> dict[str, str]:
    try:
        await supabase.table("watchlists").delete().eq("id", watch_id).eq("user_id", user["user_id"]).execute()
        return {"status": "ok"}
    except Exception:
        logger.exception("delete_watch failed")
        raise HTTPException(status_code=500, detail="Internal error")


matches_router = APIRouter(prefix="/api/watch-matches", tags=["watch matches"])


def _match_rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return [data]
    return [item for item in (data or []) if isinstance(item, dict)]


@matches_router.get("")
async def list_watch_matches(
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    """Caller's matches needing review (open by default), with question context."""
    try:
        response = await (
            supabase.table("watch_matches")
            .select("*")
            .eq("user_id", user["user_id"])
            .in_("status", ["pending", "notified", "reopened"])
            .order("created_at", desc=True)
            .limit(50)
            .execute()
        )
        matches = _match_rows(response)
    except Exception:
        logger.exception("list_watch_matches failed")
        raise HTTPException(status_code=500, detail="Internal error")

    question_ids = list(
        dict.fromkeys(str(m["question_id"]) for m in matches if m.get("question_id"))
    )
    questions_by_id: dict[str, dict[str, Any]] = {}
    if question_ids:
        questions_response = await (
            supabase.table("research_questions")
            .select("id,decision_text,status,project_id")
            .in_("id", question_ids)
            .execute()
        )
        questions_by_id = {
            str(q["id"]): q for q in _match_rows(questions_response) if q.get("id")
        }
    paper_ids = list(dict.fromkeys(str(m["paper_id"]) for m in matches if m.get("paper_id")))
    titles_by_paper: dict[str, str] = {}
    if paper_ids:
        papers_response = await (
            supabase.table("papers")
            .select("id,title")
            .in_("id", paper_ids)
            .execute()
        )
        titles_by_paper = {
            str(p["id"]): str(p.get("title") or "")
            for p in _match_rows(papers_response)
            if p.get("id")
        }

    return [
        {
            **match,
            "paper_title": titles_by_paper.get(str(match.get("paper_id") or "")),
            "question_decision": (
                questions_by_id.get(str(match.get("question_id") or ""), {}).get("decision_text")
            ),
            "question_status": (
                questions_by_id.get(str(match.get("question_id") or ""), {}).get("status")
            ),
            "project_id": (
                questions_by_id.get(str(match.get("question_id") or ""), {}).get("project_id")
            ),
        }
        for match in matches
    ]


async def _set_match_status(
    match_id: str, user_id: str, supabase: Any, status: str
) -> dict[str, Any]:
    loaded = await (
        supabase.table("watch_matches")
        .select("*")
        .eq("id", match_id)
        .eq("user_id", user_id)
        .maybe_single()
        .execute()
    )
    row = _match_rows(loaded)
    if not row:
        raise HTTPException(status_code=404, detail="Watch match not found")
    if row[0].get("status") == status:
        return row[0]
    updated = await (
        supabase.table("watch_matches")
        .update({"status": status})
        .eq("id", match_id)
        .eq("user_id", user_id)
        .execute()
    )
    updated_rows = _match_rows(updated)
    return updated_rows[0] if updated_rows else {**row[0], "status": status}


@matches_router.post("/{match_id}/dismiss")
async def dismiss_watch_match(
    match_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    del request
    try:
        return await _set_match_status(match_id, user["user_id"], supabase, "dismissed")
    except HTTPException:
        raise
    except Exception:
        logger.exception("dismiss_watch_match failed")
        raise HTTPException(status_code=500, detail="Internal error")


@matches_router.post("/{match_id}/reopen")
async def reopen_watch_match(
    match_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    supabase: Any = Depends(get_supabase),
) -> Any:
    del request
    try:
        return await _set_match_status(match_id, user["user_id"], supabase, "reopened")
    except HTTPException:
        raise
    except Exception:
        logger.exception("reopen_watch_match failed")
        raise HTTPException(status_code=500, detail="Internal error")
