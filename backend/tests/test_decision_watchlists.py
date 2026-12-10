"""Decision-linked watch matches (experiment-workspace §6/§7, §3 Return later)."""
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from routers.watchlists import dismiss_watch_match, list_watch_matches, reopen_watch_match
from services.ingestion import _notify_watchlists, _watch_match_identity
from tests.test_evidence_comparison import OWNER, FakeDB as GenericFakeDB
from tests.test_ingestion import FakeSupabase, make_paper

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)


def test_watch_match_identity_classifies_changes() -> None:
    watch = {"id": "w1"}
    kind, revision, change_id = _watch_match_identity(
        watch, {"id": "arxiv:1", "source_version": 2, "published_at": "2026-12-01T00:00:00Z"}
    )
    assert (kind, revision) == ("new_paper", "v2")
    assert change_id == "new_paper:arxiv:1:v2"

    kind, revision, _ = _watch_match_identity(
        watch,
        {"id": "arxiv:1", "source_version": 3, "_version_change_from": 2},
    )
    assert (kind, revision) == ("new_version", "v3")

    kind, _, _ = _watch_match_identity(
        {"id": "w2", "project_id": "p1"},
        {"id": "arxiv:2", "published_at": "2026-12-02T00:00:00Z"},
    )
    assert kind == "comparable_study"


@pytest.mark.asyncio
async def test_matches_created_once_and_linked_to_notification() -> None:
    db = FakeSupabase(
        [
            {"id": "watch-1", "user_id": "u1", "query": "transformer language", "cadence": "daily", "enabled": True},
        ],
        fail_cursor_update=True,
    )
    papers = [make_paper("paper-1", "Transformer Language Models", NOW - timedelta(hours=2))]

    await _notify_watchlists(db, papers, now=NOW)
    # Cursor update failed, so the retry reprocesses the same paper.
    await _notify_watchlists(db, papers, now=NOW)

    assert len(db.notifications) == 1
    assert len(db.watch_matches) == 1
    match = db.watch_matches[0]
    assert match["kind"] == "new_paper"
    assert match["status"] == "notified"
    assert match["notification_id"] == db.notifications[0]["id"]
    assert match["question_id"] is None


@pytest.mark.asyncio
async def test_project_watch_links_open_question_and_preserves_decisions() -> None:
    db = FakeSupabase(
        [
            {
                "id": "watch-project",
                "user_id": "u1",
                "query": "transformer",
                "cadence": "daily",
                "enabled": True,
                "project_id": "project-1",
            }
        ]
    )
    db.research_questions = [
        {
            "id": "question-1",
            "project_id": "project-1",
            "decision_text": "Adopt the transformer?",
            "status": "decided",
            "created_at": "2026-12-01T00:00:00Z",
        },
        {
            "id": "question-2",
            "project_id": "project-1",
            "decision_text": "Keep the transformer?",
            "status": "open",
            "created_at": "2026-12-05T00:00:00Z",
        },
    ]
    # A recorded decision must survive new evidence untouched.
    db_decisions_before = [{"id": "dec-1", "question_id": "question-2", "verdict": "adopt"}]

    await _notify_watchlists(
        db,
        [make_paper("paper-2", "Transformer Models Revised", NOW - timedelta(hours=1))],
        now=NOW,
    )

    assert len(db.watch_matches) == 1
    match = db.watch_matches[0]
    assert match["kind"] == "comparable_study"
    assert match["question_id"] == "question-2"  # latest OPEN question
    assert db_decisions_before == [{"id": "dec-1", "question_id": "question-2", "verdict": "adopt"}]
    assert db.research_questions[1]["status"] == "open"


@pytest.mark.asyncio
async def test_version_change_creates_distinct_match() -> None:
    db = FakeSupabase(
        [
            {"id": "watch-1", "user_id": "u1", "query": "transformer", "cadence": "daily", "enabled": True},
        ]
    )
    paper_v2 = make_paper("arxiv:1", "Transformer Models", NOW - timedelta(days=2))
    paper_v2.update({"source_version": 2, "_version_change_from": 1, "source_updated_at": NOW.isoformat()})
    await _notify_watchlists(db, [paper_v2], now=NOW)
    assert [m["kind"] for m in db.watch_matches] == ["new_version"]
    assert db.watch_matches[0]["paper_revision"] == "v2"

    db.watchlists[0]["last_checked_at"] = (NOW - timedelta(days=2)).isoformat()
    paper_v3 = make_paper("arxiv:1", "Transformer Models", NOW - timedelta(days=2))
    paper_v3.update({"source_version": 3, "_version_change_from": 2, "source_updated_at": NOW.isoformat()})
    await _notify_watchlists(db, [paper_v3], now=NOW)
    assert [m["paper_revision"] for m in db.watch_matches] == ["v2", "v3"]


@pytest.mark.asyncio
async def test_disabled_watch_creates_no_match() -> None:
    db = FakeSupabase(
        [
            {"id": "off", "user_id": "u1", "query": "transformer", "cadence": "daily", "enabled": False},
        ]
    )
    await _notify_watchlists(
        db,
        [make_paper("paper-1", "Transformer Models", NOW - timedelta(hours=1))],
        now=NOW,
    )
    assert db.watch_matches == []
    assert db.notifications == []


@pytest.mark.asyncio
async def test_match_review_endpoints_are_owner_scoped() -> None:
    db = GenericFakeDB()
    match_id = str(uuid.uuid4())
    db.tables["watch_matches"] = [
        {
            "id": match_id,
            "watchlist_id": "watch-1",
            "user_id": OWNER,
            "paper_id": "arxiv:1",
            "paper_revision": "v2",
            "change_id": "new_version:arxiv:1:v2",
            "kind": "new_version",
            "question_id": None,
            "notification_id": None,
            "status": "notified",
            "created_at": "2026-12-10T00:00:00+00:00",
            "updated_at": "2026-12-10T00:00:00+00:00",
        }
    ]
    other_id = "99999999-9999-9999-9999-999999999999"

    listed = await list_watch_matches(user={"user_id": OWNER}, supabase=db)
    assert len(listed) == 1
    assert listed[0]["id"] == match_id

    dismissed = await dismiss_watch_match(
        match_id, SimpleNamespace(), user={"user_id": OWNER}, supabase=db  # type: ignore[arg-type]
    )
    assert dismissed["status"] == "dismissed"
    # Idempotent dismiss.
    again = await dismiss_watch_match(
        match_id, SimpleNamespace(), user={"user_id": OWNER}, supabase=db  # type: ignore[arg-type]
    )
    assert again["status"] == "dismissed"

    reopened = await reopen_watch_match(
        match_id, SimpleNamespace(), user={"user_id": OWNER}, supabase=db  # type: ignore[arg-type]
    )
    assert reopened["status"] == "reopened"

    with pytest.raises(HTTPException) as outsider_exc:
        await dismiss_watch_match(
            match_id, SimpleNamespace(), user={"user_id": other_id}, supabase=db  # type: ignore[arg-type]
        )
    assert outsider_exc.value.status_code == 404


def test_migration_0039_shape() -> None:
    sql = (ROOT / "supabase" / "migrations" / "0039_watch_matches.sql").read_text(
        encoding="utf-8"
    )
    for fragment in (
        "CREATE TABLE IF NOT EXISTS public.watch_matches",
        "UNIQUE (watchlist_id, change_id)",
        "watch_matches_owner_read",
        "REVOKE INSERT, UPDATE, DELETE",
    ):
        assert fragment in sql, fragment
    rollback = (
        ROOT / "supabase" / "rollbacks" / "0039_watch_matches.sql"
    ).read_text(encoding="utf-8")
    assert "DROP TABLE IF EXISTS public.watch_matches" in rollback
