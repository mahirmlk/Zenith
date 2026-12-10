"""Bounded project-question investigation (experiment-workspace §4/§5/§6).

Path: resolve eligible sources once -> ensure versioned chunks -> retrieve
(FTS + optional vector + BM25, merged by reciprocal rank fusion) -> extract
numeric candidates with exact excerpts -> verify excerpts against stored
chunk text -> compare under deterministic rules -> report gaps. The loop
runs at most two additional gap-focused rounds and always records why it
stopped. Unsupported numbers are withheld, never persisted as claims.
"""
import hashlib
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any, Optional

from services.comparison_rules import (
    ConditionSet,
    ReportedResult,
    decide_winner,
)
from services.embeddings import embed_text
from services.evidence_chunks import build_paper_version, load_chunks_for_sources
from services.evidence_store import (
    excerpt_hash,
    extraction_cache_key,
    verify_against_chunk,
)
from services.retrieval import bm25_scores_texts, query_terms, reciprocal_rank_fusion
from services.spend_meter import BillingContext

logger = logging.getLogger(__name__)

_MAX_ROUNDS = 3  # initial round + two additional (§4 narrow loop)
_MAX_SOURCES = 200
_MAX_CHUNK_BUILDS = 100
_CLAIMS_LIMIT = 20

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_SPLIT_RE = re.compile(r"\bsplit\s+([A-Za-z0-9_-]+)", re.IGNORECASE)
_VERSION_RE = re.compile(r"\bversion\s+(v\d+)", re.IGNORECASE)
_BASELINE_RE = re.compile(r"\b(against|versus|vs\.?)\b", re.IGNORECASE)


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return [data]
    return [item for item in (data or []) if isinstance(item, dict)]


def _row(response: Any) -> dict[str, Any] | None:
    rows = _rows(response)
    return rows[0] if rows else None


def _metric_name(sentence: str, question: dict[str, Any]) -> str | None:
    lowered = sentence.lower()
    target = question.get("target_metric") or {}
    target_name = str(target.get("name") or "") if isinstance(target, dict) else ""
    if "recall@10" in lowered or "recall_at_10" in lowered:
        return "recall_at_10"
    if "mrr" in lowered:
        return "mrr"
    if "latency" in lowered:
        return "median_latency"
    return target_name or None


def _metric_scale(sentence: str, value_end: int, question: dict[str, Any]) -> str | None:
    tail = sentence[value_end : value_end + 12].lower()
    if tail.startswith("%"):
        return "percent"
    if re.match(r"\s*ms\b", tail):
        return "ms"
    target = question.get("target_metric") or {}
    scale = str(target.get("scale") or "") if isinstance(target, dict) else ""
    scale = scale.strip().lower()
    return scale or None


def extract_candidates(
    chunks: list[dict[str, Any]],
    question: dict[str, Any],
    query_text: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract numeric candidates and non-numeric evidence from ranked chunks.

    Pure and deterministic so evals can score the real extraction code.
    A sentence qualifies with at least two substantive query-term overlaps
    (or 34% coverage): a single accidental overlap is not evidence, while
    the legacy 34%-only gate silently dropped valid low-coverage answers.
    Gap-focused rounds pass their expanded `query_text` here.
    """
    from security.prompt_injection import scan_untrusted

    metric = question.get("target_metric") or {}
    metric_direction = str(metric.get("direction") or "higher") if isinstance(metric, dict) else "higher"
    metric_scale_q = str(metric.get("scale") or "") if isinstance(metric, dict) else ""
    baseline_name = str(question.get("baseline") or "") or None
    terms_source = query_text or (
        f"{question.get('decision_text') or ''} {question.get('dataset') or ''} "
        f"{metric.get('name') or '' if isinstance(metric, dict) else ''}"
    )
    terms = query_terms(terms_source)

    numeric: list[dict[str, Any]] = []
    non_numeric: list[dict[str, Any]] = []
    for chunk in chunks:
        text = str(chunk.get("text") or "")
        if not text or scan_untrusted(text):
            continue
        if terms:
            overlap = terms.intersection(query_terms(text))
            # Abstention guard: a single accidental term overlap is not
            # evidence. Require two substantive overlaps or 34% coverage.
            if not overlap or not (
                len(overlap) >= 2 or len(overlap) / len(terms) >= 0.34
            ):
                continue
        locator = chunk.get("locator") or {}
        base = {
            "chunk_id": str(chunk.get("id") or ""),
            "paper_id": chunk.get("paper_id"),
            "paper_version_id": chunk.get("paper_version_id"),
            "project_document_id": chunk.get("project_document_id"),
            "source_revision": chunk.get("source_revision"),
            "sentence": text,
            "locator": locator,
        }
        numbers = [
            match
            for match in _NUMBER_RE.finditer(text)
            # Skip version tags ("v2") and metric suffixes ("Recall@10"):
            # a value cannot be glued to a preceding letter or '@'.
            if not (
                match.start() > 0
                and (text[match.start() - 1].isalpha() or text[match.start() - 1] == "@")
            )
        ]
        if not numbers:
            non_numeric.append(base)
            continue
        first = numbers[0]
        value = float(first.group(0))
        baseline_value: float | None = None
        method_is_baseline = False
        lowered = text.lower()
        if baseline_name and baseline_name.lower() in lowered:
            prefix = lowered[: first.start()]
            if baseline_name.lower() in prefix and "against" not in prefix:
                method_is_baseline = True
        if not method_is_baseline and len(numbers) >= 2 and _BASELINE_RE.search(text):
            baseline_value = float(numbers[1].group(0))
        split_match = _SPLIT_RE.search(text)
        version_match = _VERSION_RE.search(text)
        reranked = "rerank" in lowered
        candidate = {
            **base,
            "value": value,
            "unit": _metric_scale(text, first.end(), question),
            "method": (
                baseline_name
                if method_is_baseline and baseline_name
                else ("proposed" if baseline_value is not None else f"paper:{chunk.get('paper_id') or chunk.get('project_document_id')}")
            ),
            "baseline_method": baseline_name if baseline_value is not None else None,
            "baseline_value": baseline_value,
            "condition": {
                "task": None,
                "dataset": question.get("dataset") or None,
                "dataset_version": version_match.group(1) if version_match else None,
                "split": split_match.group(1) if split_match else None,
                "metric_name": _metric_name(text, question),
                "metric_scale": _metric_scale(text, first.end(), question) or metric_scale_q or None,
                "metric_direction": metric_direction,
                "protocol": "reranked" if reranked else None,
                "compute": "cpu" if "cpu" in lowered else None,
            },
        }
        numeric.append(candidate)
    return numeric, non_numeric


def _to_reported(candidate: dict[str, Any]) -> ReportedResult:
    condition = candidate.get("condition") or {}
    return ReportedResult(
        paper_id=str(candidate.get("paper_id") or candidate.get("project_document_id") or ""),
        method=str(candidate.get("method") or "unknown"),
        value=candidate.get("value"),
        unit=candidate.get("unit"),
        conditions=ConditionSet(
            task=condition.get("task"),
            dataset=condition.get("dataset"),
            dataset_version=condition.get("dataset_version"),
            split=condition.get("split"),
            metric_name=condition.get("metric_name"),
            metric_scale=condition.get("metric_scale"),
            metric_direction=condition.get("metric_direction") or "higher",
            protocol=condition.get("protocol"),
            compute=condition.get("compute"),
        ),
        baseline_method=candidate.get("baseline_method"),
        baseline_value=candidate.get("baseline_value"),
    )


async def _retrieve_chunk_ids(
    supabase: Any,
    *,
    query_text: str,
    chunks: list[dict[str, Any]],
    paper_ids: list[str],
    project_id: str,
    user_id: str,
    run_id: str | None,
) -> tuple[list[str], list[str]]:
    """FTS + optional vector + BM25 rankings merged with RRF. Modes logged."""
    modes: list[str] = []
    rankings: list[list[str]] = []
    chunk_ids = [str(c["id"]) for c in chunks if c.get("id")]

    try:
        fts_response = await supabase.rpc(
            "search_evidence_chunks",
            {
                "p_query": query_text,
                "p_paper_ids": paper_ids or None,
                "p_project_id": project_id,
                "p_limit": 50,
            },
        ).execute()
        fts_ids = [
            str(r["chunk_id"])
            for r in _rows(fts_response)
            if r.get("chunk_id") and str(r["chunk_id"]) in chunk_ids
        ]
        if fts_ids:
            rankings.append(fts_ids)
            modes.append("fts")
    except Exception:
        logger.debug("FTS chunk search unavailable; BM25 path only", exc_info=True)

    try:
        embedding = await embed_text(
            query_text,
            context=BillingContext(
                subject_id=user_id, run_id=run_id, operation="question_retrieval"
            ),
        )
        vector_response = await supabase.rpc(
            "match_evidence_chunks",
            {
                "p_embedding": embedding,
                "p_paper_ids": paper_ids or None,
                "p_project_id": project_id,
                "p_limit": 50,
            },
        ).execute()
        vector_ids = [
            str(r["chunk_id"])
            for r in _rows(vector_response)
            if r.get("chunk_id") and str(r["chunk_id"]) in chunk_ids
        ]
        if vector_ids:
            rankings.append(vector_ids)
            modes.append("vector")
    except Exception:
        modes.append("vector_unavailable")

    texts = [str(c.get("text") or "") for c in chunks]
    scores = bm25_scores_texts(query_text, texts)
    bm25_ids = [
        chunk_ids[i]
        for i in sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)
        if scores[i] > 0
    ]
    if bm25_ids:
        rankings.append(bm25_ids)
        modes.append("bm25")

    if not rankings:
        return [], modes
    fused = reciprocal_rank_fusion(rankings)
    return [cid for cid, _score in fused], modes


async def _persist_candidates(
    supabase: Any,
    *,
    question: dict[str, Any],
    user_id: str,
    run_id: str | None,
    candidates: list[dict[str, Any]],
    chunks_by_id: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Persist verified candidates as claims; withhold unverified excerpts."""
    persisted: list[dict[str, Any]] = []
    withheld = 0
    for candidate in candidates[:_CLAIMS_LIMIT]:
        chunk = chunks_by_id.get(str(candidate.get("chunk_id") or ""))
        if chunk is None:
            withheld += 1
            continue
        locator = candidate.get("locator") or {}
        if not verify_against_chunk(
            str(chunk.get("text") or ""), str(candidate["sentence"]), locator
        ):
            withheld += 1
            continue
        cache_key = extraction_cache_key(
            str(candidate.get("source_revision") or "project-document"),
            "regex-sentence-split-v1",
            "deterministic",
            "prompt-none",
            "claims-v1",
            str(candidate.get("chunk_id") or ""),
            excerpt_hash(str(candidate["sentence"])),
        )
        # Reuse a cached extraction payload when present (same source revision).
        cached = await (
            supabase.table("extraction_cache")
            .select("claim_payload")
            .eq("cache_key", cache_key)
            .maybe_single()
            .execute()
        )
        cached_row = _row(cached)
        payload_source: dict[str, Any] = (
            dict(cached_row["claim_payload"])
            if cached_row and isinstance(cached_row.get("claim_payload"), dict)
            else candidate
        )
        claim_payload = {
            "question_id": question["id"],
            "project_id": question["project_id"],
            "run_id": run_id,
            "claim_text": str(payload_source.get("sentence") or candidate["sentence"]),
            "condition": payload_source.get("condition") or candidate.get("condition") or {},
            "value_numeric": payload_source.get("value", candidate.get("value")),
            "unit": payload_source.get("unit", candidate.get("unit")),
            "provenance": "extractive",
            "extraction_cache_key": cache_key,
            "status": "supported",
            "created_by": user_id,
        }
        created = await supabase.table("claims").insert(claim_payload).execute()
        claim_row = _row(created)
        if claim_row is None or not claim_row.get("id"):
            withheld += 1
            continue
        if cached_row is None:
            await supabase.table("extraction_cache").insert(
                {
                    "cache_key": cache_key,
                    "claim_payload": {
                        "sentence": candidate["sentence"],
                        "value": candidate.get("value"),
                        "unit": candidate.get("unit"),
                        "condition": candidate.get("condition") or {},
                    },
                }
            ).execute()
        await supabase.table("claim_evidence").insert(
            {
                "claim_id": claim_row["id"],
                "chunk_id": candidate["chunk_id"],
                "paper_version_id": candidate.get("paper_version_id"),
                "excerpt": str(candidate["sentence"]),
                "excerpt_hash": excerpt_hash(str(candidate["sentence"])),
                "locator": candidate.get("locator") or {},
                "relation": "supports",
                "verified": True,
            }
        ).execute()
        persisted.append({**candidate, "claim_id": str(claim_row["id"])})
    return persisted, withheld


def _compute_gaps(
    *,
    candidates: list[dict[str, Any]],
    non_numeric_papers: set[str],
    scoped_paper_ids: list[str] | None = None,
) -> list[str]:
    gaps: list[str] = []
    if candidates:
        if any(not (c.get("condition") or {}).get("split") for c in candidates):
            gaps.append("split_not_reported")
        if any(not (c.get("condition") or {}).get("dataset_version") for c in candidates):
            gaps.append("dataset_version_not_reported")
        if all(c.get("baseline_value") is None for c in candidates):
            gaps.append("no_matched_baseline_reported")
    if scoped_paper_ids:
        # Coverage means a numeric candidate: a paper with only abstract
        # sentences still needs a gap-focused round before we conclude.
        covered = {str(c.get("paper_id") or "") for c in candidates}
        if any(pid not in covered for pid in scoped_paper_ids):
            gaps.append("sources_without_candidates")
    for paper_id in sorted(non_numeric_papers):
        gaps.append(f"abstract_only_evidence:{paper_id}")
    return gaps


async def run_investigation(
    supabase: Any,
    *,
    question: dict[str, Any],
    user_id: str,
    run_id: str | None = None,
    is_cancelled: Optional[Callable[[], Awaitable[bool]]] = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Execute the bounded investigation; returns the JSON result payload."""
    project_id = str(question["project_id"])
    sources_response = await (
        supabase.table("project_sources")
        .select("paper_id")
        .eq("project_id", project_id)
        .range(0, _MAX_SOURCES - 1)
        .execute()
    )
    paper_ids = list(
        dict.fromkeys(
            str(r["paper_id"])
            for r in _rows(sources_response)
            if r.get("paper_id")
        )
    )

    papers_by_id: dict[str, dict[str, Any]] = {}
    if paper_ids:
        papers_response = await (
            supabase.table("papers")
            .select("id,title,abstract,license")
            .in_("id", paper_ids)
            .execute()
        )
        for paper in _rows(papers_response):
            if paper.get("id"):
                papers_by_id[str(paper["id"])] = paper
        for paper in list(papers_by_id.values())[:_MAX_CHUNK_BUILDS]:
            await build_paper_version(supabase, paper)

    chunks = await load_chunks_for_sources(
        supabase, paper_ids=paper_ids, project_id=project_id
    )
    if not chunks:
        return {
            "question_id": str(question["id"]),
            "stop_reason": "no_sources",
            "retrieval_modes": ["none"],
            "rounds": 0,
            "gaps": ["no_sources_attached"],
            "winner": None,
            "rows": [],
            "claims_persisted": 0,
            "withheld": 0,
        }

    chunks_by_id = {str(c["id"]): c for c in chunks if c.get("id")}
    decision_text = str(question.get("decision_text") or "")
    target_metric = question.get("target_metric") or {}
    metric_name = str(target_metric.get("name") or "") if isinstance(target_metric, dict) else ""
    query_text = f"{decision_text} {metric_name}".strip()

    seen_chunk_ids: set[str] = set()
    all_candidates: list[dict[str, Any]] = []
    non_numeric_papers: set[str] = set()
    modes_seen: list[str] = []
    stop_reason = "converged"
    rounds = 0

    for round_index in range(_MAX_ROUNDS):
        rounds = round_index + 1
        ranked_ids, modes = await _retrieve_chunk_ids(
            supabase,
            query_text=query_text,
            chunks=chunks,
            paper_ids=paper_ids,
            project_id=project_id,
            user_id=user_id,
            run_id=run_id,
        )
        for mode in modes:
            if mode not in modes_seen:
                modes_seen.append(mode)
        ranked_chunks = [chunks_by_id[cid] for cid in ranked_ids if cid in chunks_by_id]
        numeric, non_numeric = extract_candidates(ranked_chunks, question, query_text)
        for item in non_numeric:
            key = str(item.get("paper_id") or item.get("project_document_id") or "")
            if key:
                non_numeric_papers.add(key)
        fresh = [c for c in numeric if str(c.get("chunk_id")) not in seen_chunk_ids]
        for candidate in fresh:
            seen_chunk_ids.add(str(candidate.get("chunk_id")))
        all_candidates.extend(fresh)

        if is_cancelled is not None and await is_cancelled():
            stop_reason = "cancelled"
            break
        if round_index > 0 and not fresh:
            stop_reason = "no_new_evidence"
            break
        gaps_now = _compute_gaps(
            candidates=all_candidates,
            non_numeric_papers=non_numeric_papers,
            scoped_paper_ids=paper_ids,
        )
        wants_more = any(
            gap in gaps_now
            for gap in (
                "split_not_reported",
                "no_matched_baseline_reported",
                "sources_without_candidates",
            )
        )
        if wants_more and round_index < _MAX_ROUNDS - 1:
            query_text = f"{decision_text} {metric_name} split baseline".strip()
            continue
        stop_reason = "max_rounds" if wants_more else "converged"
        break

    decision = decide_winner([_to_reported(c) for c in all_candidates])
    gaps = _compute_gaps(
        candidates=all_candidates,
        non_numeric_papers=non_numeric_papers,
        scoped_paper_ids=paper_ids,
    )
    if decision.winner_paper_id is None and all_candidates:
        gaps.append(f"no_winner:{decision.reason}")

    persisted: list[dict[str, Any]] = []
    withheld = 0
    if persist and stop_reason != "cancelled":
        persisted, withheld = await _persist_candidates(
            supabase,
            question=question,
            user_id=user_id,
            run_id=run_id,
            candidates=all_candidates,
            chunks_by_id=chunks_by_id,
        )
    elif persist:
        # Cancelled investigations keep partial candidates unpersisted:
        # a cancelled run publishes no claims.
        withheld = len(all_candidates)

    persisted_by_chunk = {str(p.get("chunk_id")): p for p in persisted}
    rows: list[dict[str, Any]] = []
    candidate_papers: dict[str, dict[str, Any]] = {}
    for candidate in all_candidates:
        key = str(candidate.get("paper_id") or candidate.get("project_document_id") or "unknown")
        candidate_papers.setdefault(key, candidate)
    for paper_id in paper_ids:
        paper_row = papers_by_id.get(paper_id)
        paper_candidate = candidate_papers.get(paper_id)
        if paper_candidate is not None:
            candidate = paper_candidate
            row_status = "reported"
            persisted_row = persisted_by_chunk.get(str(candidate.get("chunk_id")))
            rows.append(
                {
                    "paper_id": paper_id,
                    "document_id": None,
                    "title": (paper_row or {}).get("title") or paper_id,
                    "status": row_status,
                    "value": candidate.get("value"),
                    "unit": candidate.get("unit"),
                    "condition": candidate.get("condition") or {},
                    "claim_id": (persisted_row or {}).get("claim_id"),
                    "chunk_id": candidate.get("chunk_id"),
                    "evidence_status": "abstract_only",
                }
            )
        elif paper_id in non_numeric_papers:
            rows.append(
                {
                    "paper_id": paper_id,
                    "document_id": None,
                    "title": (paper_row or {}).get("title") or paper_id,
                    "status": "abstract_only",
                    "value": None,
                    "unit": None,
                    "condition": {},
                    "claim_id": None,
                    "chunk_id": None,
                    "evidence_status": "abstract_only",
                }
            )
        elif paper_row is not None and not (paper_row.get("abstract") or "").strip():
            rows.append(
                {
                    "paper_id": paper_id,
                    "document_id": None,
                    "title": paper_row.get("title") or paper_id,
                    "status": "extraction_failed",
                    "value": None,
                    "unit": None,
                    "condition": {},
                    "claim_id": None,
                    "chunk_id": None,
                    "evidence_status": "extraction_failed",
                }
            )
        else:
            rows.append(
                {
                    "paper_id": paper_id,
                    "document_id": None,
                    "title": (paper_row or {}).get("title") or paper_id,
                    "status": "not_reported",
                    "value": None,
                    "unit": None,
                    "condition": {},
                    "claim_id": None,
                    "chunk_id": None,
                    "evidence_status": "abstract_only",
                }
            )

    return {
        "question_id": str(question["id"]),
        "stop_reason": stop_reason,
        "retrieval_modes": modes_seen or ["none"],
        "rounds": rounds,
        "gaps": gaps,
        "winner": {
            "winner_paper_id": decision.winner_paper_id,
            "winner_method": decision.winner_method,
            "reason": decision.reason,
            "comparable_paper_ids": decision.comparable_paper_ids,
            "mismatches": decision.mismatches,
        },
        "rows": rows,
        "claims_persisted": len(persisted),
        "withheld": withheld,
        "candidates_digest": hashlib.sha256(
            "|".join(sorted(str(c.get("chunk_id")) for c in all_candidates)).encode("utf-8")
        ).hexdigest(),
    }


async def run_question_run(run_id: str, user_id: str, question_id: str) -> dict[str, Any]:
    """Worker entry point: investigate one question run and finalize it."""
    from services.run_store import run_store
    from services.supabase_client import get_supabase

    supabase = await get_supabase()
    question_response = await (
        supabase.table("research_questions")
        .select("*")
        .eq("id", question_id)
        .maybe_single()
        .execute()
    )
    question = _row(question_response)
    if question is None:
        await run_store.finalize(run_id, status="failed", reason="question_not_found")
        raise RuntimeError("Question not found for investigation run")

    async def _is_cancelled() -> bool:
        state = await run_store.get(run_id)
        return bool(state and state.status == "cancelled")

    await run_store.add_event(
        run_id, "agent_step", {"agent": "investigation", "status": "running"}
    )
    payload = await run_investigation(
        supabase,
        question=question,
        user_id=user_id,
        run_id=run_id,
        is_cancelled=_is_cancelled,
        persist=True,
    )
    if payload.get("stop_reason") == "cancelled":
        await run_store.finalize(run_id, status="cancelled")
        return payload
    await run_store.finalize(
        run_id,
        status="complete",
        results=[payload],
        event_payload=payload,
    )
    return payload
