"""Evidence comparison tests (experiment-workspace §4): chunks, extraction,
investigation outcomes, claim evidence and corrections. Offline fakes only.
"""
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from routers.claims import ClaimReviewCreate, get_claim_evidence, review_claim
from services.evidence_chunks import build_paper_version, sentence_spans
from services.evidence_store import (
    Claim,
    EvidenceItem,
    validate_evidence_against_chunks,
    verify_excerpt,
)
from services.question_investigation import extract_candidates, run_investigation
from services.retrieval import bm25_scores_texts, hybrid_rank, reciprocal_rank_fusion

ROOT = Path(__file__).resolve().parents[2]
OWNER = "11111111-1111-1111-1111-111111111111"
EDITOR = "22222222-2222-2222-2222-222222222222"
VIEWER = "33333333-3333-3333-3333-333333333333"
OUTSIDER = "44444444-4444-4444-4444-444444444444"
PROJECT_ID = "55555555-5555-5555-5555-555555555555"
QUESTION_ID = "66666666-6666-6666-6666-666666666666"


class FakeQuery:
    def __init__(self, db: "FakeDB", table: str) -> None:
        self.db = db
        self.table_name = table
        self.filters: dict[str, Any] = {}
        self.action = "select"
        self.payload: Any = None
        self.is_single = False
        self.order_key: str | None = None
        self.order_desc = False
        self.range_bounds: tuple[int, int] | None = None
        self.limit_value: int | None = None

    def select(self, *_args: Any) -> "FakeQuery":
        return self

    def eq(self, key: str, value: Any) -> "FakeQuery":
        self.filters[key] = value
        return self

    def is_(self, key: str, value: Any) -> "FakeQuery":
        if value == "null":
            self.filters[f"{key}__is_null"] = True
        return self

    def in_(self, key: str, values: Any) -> "FakeQuery":
        self.filters[key] = ("__in__", list(values))
        return self

    def lt(self, key: str, value: Any) -> "FakeQuery":
        self.filters[f"lt:{key}"] = value
        return self

    def maybe_single(self) -> "FakeQuery":
        self.is_single = True
        return self

    def order(self, key: str, desc: bool = False) -> "FakeQuery":
        self.order_key = key
        self.order_desc = desc
        return self

    def range(self, start: int, end: int) -> "FakeQuery":
        self.range_bounds = (start, end)
        return self

    def limit(self, count: int) -> "FakeQuery":
        self.limit_value = count
        return self

    def insert(self, payload: Any) -> "FakeQuery":
        self.action = "insert"
        self.payload = payload
        return self

    def update(self, payload: Any) -> "FakeQuery":
        self.action = "update"
        self.payload = payload
        return self

    def upsert(self, payload: Any, **_kwargs: Any) -> "FakeQuery":
        self.action = "upsert"
        self.payload = payload
        return self

    def delete(self) -> "FakeQuery":
        self.action = "delete"
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        for key, expected in self.filters.items():
            if key.endswith("__is_null"):
                if row.get(key[: -len("__is_null")]) is not None:
                    return False
            elif key.startswith("lt:"):
                actual = row.get(key[3:])
                if actual is None or not str(actual) < str(expected):
                    return False
            elif isinstance(expected, tuple) and expected and expected[0] == "__in__":
                if row.get(key) not in expected[1]:
                    return False
            elif row.get(key) != expected:
                return False
        return True

    async def execute(self) -> SimpleNamespace:
        rows = self.db.tables.setdefault(self.table_name, [])
        if self.action == "insert":
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            inserted = []
            for payload in payloads:
                row = dict(payload)
                row.setdefault("id", str(uuid.uuid4()))
                now = datetime.now(timezone.utc).isoformat()
                row.setdefault("created_at", now)
                row.setdefault("updated_at", now)
                rows.append(row)
                inserted.append(row)
            return SimpleNamespace(data=inserted)
        if self.action == "upsert":
            row = dict(self.payload)
            rows.append(row)
            return SimpleNamespace(data=[row])
        if self.action == "update":
            updated = []
            for row in rows:
                if self._matches(row):
                    row.update(self.payload)
                    updated.append(row)
            return SimpleNamespace(data=updated)
        if self.action == "delete":
            self.db.tables[self.table_name] = [r for r in rows if not self._matches(r)]
            return SimpleNamespace(data=[])
        matched = [r for r in rows if self._matches(r)]
        if self.order_key:
            matched.sort(key=lambda r: str(r.get(self.order_key) or ""), reverse=self.order_desc)
        if self.range_bounds:
            start, end = self.range_bounds
            matched = matched[start : end + 1]
        if self.limit_value is not None:
            matched = matched[: self.limit_value]
        if self.is_single:
            return SimpleNamespace(data=matched[0] if matched else None)
        return SimpleNamespace(data=matched)


class FakeDB:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "projects": [
                {"id": PROJECT_ID, "owner_id": OWNER, "title": "P", "deleted_at": None}
            ],
            "project_members": [
                {"project_id": PROJECT_ID, "user_id": EDITOR, "role": "editor"},
                {"project_id": PROJECT_ID, "user_id": VIEWER, "role": "viewer"},
            ],
            "project_sources": [],
            "papers": [],
            "paper_versions": [],
            "evidence_chunks": [],
            "research_questions": [],
            "claims": [],
            "claim_evidence": [],
            "claim_reviews": [],
            "extraction_cache": [],
            "research_runs": [],
            "project_documents": [],
            "project_document_pages": [],
        }

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self, name)

    def rpc(self, _name: str, _params: Any) -> Any:
        raise RuntimeError("rpc unavailable in fake (fallback paths exercised)")


def _paper(paper_id: str, title: str, abstract: str) -> dict[str, Any]:
    return {"id": paper_id, "title": title, "abstract": abstract, "license": None}


def _seed_project(db: FakeDB, papers: list[dict[str, Any]]) -> dict[str, Any]:
    db.tables["papers"] = list(papers)
    db.tables["project_sources"] = [
        {"id": str(uuid.uuid4()), "project_id": PROJECT_ID, "paper_id": p["id"], "created_by": OWNER}
        for p in papers
    ]
    question = {
        "id": QUESTION_ID,
        "project_id": PROJECT_ID,
        "created_by": OWNER,
        "decision_text": "Should the dense retriever replace BM25 for question answering retrieval?",
        "baseline": "BM25",
        "target_metric": {"name": "recall_at_10", "scale": "fraction", "direction": "higher"},
        "dataset": "D",
        "constraints": {},
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    db.tables["research_questions"] = [question]
    return question


DENSE_A = _paper(
    "synth-dense-a",
    "Dense retrieval for question answering",
    "We study dense retrieval for question answering. "
    "On split S of dataset D version v2 the dense retriever reaches Recall@10 of 0.72 against 0.68 for BM25. "
    "The gain is consistent.",
)
DENSE_B = _paper(
    "synth-dense-b",
    "Reranked dense retrieval",
    "We add a reranker on top of dense retrieval. "
    "With reranking on split T of dataset D version v3 the pipeline reaches Recall@10 of 0.81.",
)
BM25_PAPER = _paper(
    "synth-bm25",
    "A careful BM25 baseline",
    "We revisit BM25 keyword retrieval. "
    "BM25 reaches Recall@10 of 0.68 on split S of dataset D version v2.",
)
ABSTRACT_ONLY = _paper(
    "synth-abstract",
    "Improving retrieval objectives",
    "We present a new training objective that improves retrieval quality substantially over prior work.",
)


def test_sentence_spans_are_exact() -> None:
    text = "First sentence here. Second follows! Third?"
    spans = sentence_spans(text)
    assert [s for _, _, s in spans] == [
        "First sentence here.",
        "Second follows!",
        "Third?",
    ]
    for start, end, sentence in spans:
        assert text[start:end] == sentence


@pytest.mark.asyncio
async def test_build_paper_version_idempotent_and_chunked() -> None:
    db = FakeDB()
    version = await build_paper_version(db, DENSE_A)
    assert version is not None
    assert version["coverage"] == "abstract_only"
    chunks_after_first = len(db.tables["evidence_chunks"])
    assert chunks_after_first == 3

    again = await build_paper_version(db, DENSE_A)
    assert again is not None and again["id"] == version["id"]
    assert len(db.tables["evidence_chunks"]) == chunks_after_first
    assert len(db.tables["paper_versions"]) == 1

    empty = await build_paper_version(db, {"id": "x", "title": "t", "abstract": "  "})
    assert empty is None


def test_verify_excerpt_and_chunk_validation() -> None:
    stored = "Alpha beta. Gamma delta epsilon."
    assert verify_excerpt(stored, "Gamma delta epsilon.", 12, 32)
    assert not verify_excerpt(stored, "Gamma delta zeta.", 12, 32)
    assert verify_excerpt(stored, "Gamma delta epsilon.")
    assert not verify_excerpt(stored, "")

    claim = Claim(
        claim_text="fabricated excerpt",
        evidence=[
            EvidenceItem(
                paper_id="p1",
                chunk_id="chunk-1",
                snippet="This sentence is invented.",
                locator={"start_offset": 0, "end_offset": 24},
            )
        ],
    )
    errors = validate_evidence_against_chunks([claim], {"chunk-1": stored})
    assert errors and "unverified excerpt" in errors[0]


def test_extract_candidates_demo_sentences() -> None:
    question = {
        "decision_text": "Should dense retrieval replace BM25 for question answering?",
        "baseline": "BM25",
        "target_metric": {"name": "recall_at_10", "scale": "fraction", "direction": "higher"},
        "dataset": "D",
    }
    chunks = [
        {"id": "c1", "paper_id": "synth-dense-a", "text": DENSE_A["abstract"].split(". ")[1] + ".", "locator": {}},
        {"id": "c2", "paper_id": "synth-bm25", "text": BM25_PAPER["abstract"].split(". ")[1] + ".", "locator": {}},
    ]
    numeric, _non_numeric = extract_candidates(chunks, question)
    by_paper = {c["paper_id"]: c for c in numeric}
    assert by_paper["synth-dense-a"]["value"] == 0.72
    assert by_paper["synth-dense-a"]["baseline_value"] == 0.68
    assert by_paper["synth-dense-a"]["condition"]["split"] == "S"
    assert by_paper["synth-dense-a"]["condition"]["dataset_version"] == "v2"
    assert by_paper["synth-bm25"]["value"] == 0.68
    assert by_paper["synth-bm25"]["method"] == "BM25"


@pytest.mark.asyncio
async def test_investigation_empty_project_stays_empty() -> None:
    db = FakeDB()
    question = _seed_project(db, [])
    result = await run_investigation(db, question=question, user_id=OWNER, persist=True)
    assert result["stop_reason"] == "no_sources"
    assert result["rows"] == []
    assert result["claims_persisted"] == 0
    assert db.tables["claims"] == []


@pytest.mark.asyncio
async def test_investigation_matched_conditions_declare_winner() -> None:
    db = FakeDB()
    question = _seed_project(db, [DENSE_A, BM25_PAPER])
    result = await run_investigation(db, question=question, user_id=OWNER, persist=True)
    assert result["winner"]["winner_paper_id"] == "synth-dense-a"
    assert result["claims_persisted"] >= 2
    assert db.tables["claims"]
    evidence = db.tables["claim_evidence"]
    assert evidence and all(e["verified"] for e in evidence)
    statuses = {row["status"] for row in result["rows"]}
    assert statuses == {"reported"}


@pytest.mark.asyncio
async def test_investigation_incompatible_split_yields_no_winner() -> None:
    db = FakeDB()
    question = _seed_project(db, [DENSE_A, DENSE_B])
    result = await run_investigation(db, question=question, user_id=OWNER, persist=True)
    assert result["winner"]["winner_paper_id"] is None
    assert any(g.startswith("no_winner:") for g in result["gaps"])
    mismatches = result["winner"]["mismatches"]
    flat = {reason for reasons in mismatches.values() for reason in reasons}
    assert "mismatch:split" in flat


@pytest.mark.asyncio
async def test_investigation_abstract_only_has_no_number() -> None:
    db = FakeDB()
    question = _seed_project(db, [ABSTRACT_ONLY])
    # On-topic question for this fixture paper (the seeded dense-retriever
    # question legitimately yields not_reported for an unrelated paper).
    question["decision_text"] = "Does a new training objective improve retrieval quality?"
    question["baseline"] = None
    question["target_metric"] = None
    result = await run_investigation(db, question=question, user_id=OWNER, persist=True)
    assert result["claims_persisted"] == 0
    assert result["rows"][0]["status"] == "abstract_only"
    assert any(g.startswith("abstract_only_evidence:") for g in result["gaps"])


@pytest.mark.asyncio
async def test_claim_evidence_and_correction_flow() -> None:
    db = FakeDB()
    question = _seed_project(db, [DENSE_A, BM25_PAPER])
    result = await run_investigation(db, question=question, user_id=OWNER, persist=True)
    assert result["claims_persisted"] >= 1
    claim_id = db.tables["claims"][0]["id"]

    detail = await get_claim_evidence(
        uuid.UUID(claim_id), user={"user_id": VIEWER}, supabase=db
    )
    assert detail.evidence and detail.evidence[0].verified is True
    assert detail.evidence[0].paper_id in ("synth-dense-a", "synth-bm25")

    with pytest.raises(HTTPException) as outsider_exc:
        await get_claim_evidence(uuid.UUID(claim_id), user={"user_id": OUTSIDER}, supabase=db)
    assert outsider_exc.value.status_code == 404

    with pytest.raises(HTTPException) as viewer_exc:
        await review_claim(
            uuid.UUID(claim_id),
            ClaimReviewCreate(action="correct", corrected_value=0.99),
            request=SimpleNamespace(),  # type: ignore[arg-type]
            user={"user_id": VIEWER},
            supabase=db,
        )
    assert viewer_exc.value.status_code == 403

    review = await review_claim(
        uuid.UUID(claim_id),
        ClaimReviewCreate(action="correct", corrected_value=0.99, note="table cell recheck"),
        request=SimpleNamespace(),  # type: ignore[arg-type]
        user={"user_id": EDITOR},
        supabase=db,
    )
    assert review.status_after == "corrected"
    stored_review = db.tables["claim_reviews"][0]
    assert stored_review["original_value"]["value"] is not None
    assert stored_review["author_id"] == EDITOR
    assert db.tables["claims"][0]["status"] == "corrected"
    assert float(db.tables["claims"][0]["value_numeric"]) == 0.99


def test_rrf_and_bm25_texts() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"]])
    ids = [cid for cid, _ in fused]
    assert ids[:2] == ["a", "b"] or ids[:2] == ["b", "a"]
    assert set(ids) == {"a", "b", "c", "d"}

    scores = bm25_scores_texts("dense retrieval", ["dense retrieval works", "cooking recipes"])
    assert scores[0] > 0 == scores[1]

    ranked = hybrid_rank("quantum", [{"id": "x", "title": "Dense", "abstract": "retrieval"}])
    assert ranked == []


def test_migration_0037_shape() -> None:
    sql = (ROOT / "supabase" / "migrations" / "0037_evidence_comparison.sql").read_text(
        encoding="utf-8"
    )
    for fragment in (
        "CREATE TABLE IF NOT EXISTS public.paper_versions",
        "CREATE TABLE IF NOT EXISTS public.evidence_chunks",
        "search_tsv",
        "CREATE TABLE IF NOT EXISTS public.claims",
        "CREATE TABLE IF NOT EXISTS public.claim_evidence",
        "CREATE TABLE IF NOT EXISTS public.claim_reviews",
        "search_evidence_chunks",
        "match_evidence_chunks",
        "ENABLE ROW LEVEL SECURITY",
        "REVOKE INSERT, UPDATE, DELETE",
    ):
        assert fragment in sql, fragment
    rollback = (
        ROOT / "supabase" / "rollbacks" / "0037_evidence_comparison.sql"
    ).read_text(encoding="utf-8")
    assert "DROP TABLE IF EXISTS public.claims" in rollback
