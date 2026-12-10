"""Research-question API and source persist-before-link tests (§3/§6)."""
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from routers.projects import ProjectSourceCreate, attach_project_source
from routers.questions import (
    QuestionCreate,
    QuestionUpdate,
    create_question,
    get_question,
    list_questions,
    update_question,
)

ROOT = Path(__file__).resolve().parents[2]
OWNER = "11111111-1111-1111-1111-111111111111"
EDITOR = "22222222-2222-2222-2222-222222222222"
VIEWER = "33333333-3333-3333-3333-333333333333"
OUTSIDER = "44444444-4444-4444-4444-444444444444"
PROJECT_ID = "55555555-5555-5555-5555-555555555555"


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
        self.upsert_kwargs: dict[str, Any] = {}

    def select(self, *_args: Any) -> "FakeQuery":
        self.action = "select"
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

    def maybe_single(self) -> "FakeQuery":
        self.is_single = True
        return self

    def limit(self, count: int) -> "FakeQuery":
        self.range_bounds = (0, count - 1)
        return self

    def order(self, key: str, desc: bool = False) -> "FakeQuery":
        self.order_key = key
        self.order_desc = desc
        return self

    def range(self, start: int, end: int) -> "FakeQuery":
        self.range_bounds = (start, end)
        return self

    def insert(self, payload: Any) -> "FakeQuery":
        self.action = "insert"
        self.payload = payload
        return self

    def update(self, payload: Any) -> "FakeQuery":
        self.action = "update"
        self.payload = payload
        return self

    def upsert(self, payload: Any, **kwargs: Any) -> "FakeQuery":
        self.action = "upsert"
        self.payload = payload
        self.upsert_kwargs = kwargs
        return self

    def delete(self) -> "FakeQuery":
        self.action = "delete"
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        for key, expected in self.filters.items():
            if key.endswith("__is_null"):
                if row.get(key[: -len("__is_null")]) is not None:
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
            row = dict(self.payload)
            row.setdefault("id", str(uuid.uuid4()))
            now = datetime.now(timezone.utc).isoformat()
            row.setdefault("created_at", now)
            row.setdefault("updated_at", now)
            rows.append(row)
            return SimpleNamespace(data=[row])
        if self.action == "upsert":
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            conflict_key = self.upsert_kwargs.get("on_conflict", "id")
            ignore = bool(self.upsert_kwargs.get("ignore_duplicates"))
            returned = []
            for payload in payloads:
                existing = next(
                    (r for r in rows if r.get(conflict_key) == payload.get(conflict_key)),
                    None,
                )
                if existing is None:
                    rows.append(dict(payload))
                    returned.append(payload)
                elif not ignore:
                    existing.update(payload)
                    returned.append(existing)
                else:
                    returned.append(existing)
            return SimpleNamespace(data=returned)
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
        if self.is_single:
            return SimpleNamespace(data=matched[0] if matched else None)
        return SimpleNamespace(data=matched)


class FakeDB:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "projects": [
                {
                    "id": PROJECT_ID,
                    "owner_id": OWNER,
                    "title": "Retrieval project",
                    "deleted_at": None,
                }
            ],
            "project_members": [
                {"project_id": PROJECT_ID, "user_id": EDITOR, "role": "editor"},
                {"project_id": PROJECT_ID, "user_id": VIEWER, "role": "viewer"},
            ],
            "papers": [],
            "project_sources": [],
            "research_questions": [],
        }

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self, name)


def _body() -> QuestionCreate:
    return QuestionCreate(
        decision_text="Should BM25 be replaced by a dense retriever?",
        baseline="BM25",
        target_metric={"name": "recall_at_10", "scale": "fraction", "direction": "higher"},
        dataset="D v2 split S",
        constraints={"cpu": "16 GB laptop", "peak_ram_gb_max": 12},
    )


@pytest.mark.asyncio
async def test_owner_and_editor_create_question() -> None:
    db = FakeDB()
    created = await create_question(
        uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": OWNER}, supabase=db
    )
    assert created.decision_text.startswith("Should BM25")
    assert created.target_metric is not None
    assert created.target_metric.name == "recall_at_10"
    assert created.status == "open"

    editor_created = await create_question(
        uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": EDITOR}, supabase=db
    )
    assert editor_created.created_by == uuid.UUID(EDITOR)
    assert len(db.tables["research_questions"]) == 2


@pytest.mark.asyncio
async def test_viewer_cannot_create_but_can_list() -> None:
    db = FakeDB()
    await create_question(uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": OWNER}, supabase=db)
    with pytest.raises(HTTPException) as exc:
        await create_question(
            uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": VIEWER}, supabase=db
        )
    assert exc.value.status_code == 403

    listed = await list_questions(
        uuid.UUID(PROJECT_ID), user={"user_id": VIEWER}, supabase=db
    )
    assert len(listed) == 1


@pytest.mark.asyncio
async def test_outsider_gets_404_everywhere() -> None:
    db = FakeDB()
    created = await create_question(
        uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": OWNER}, supabase=db
    )
    with pytest.raises(HTTPException) as list_exc:
        await list_questions(uuid.UUID(PROJECT_ID), user={"user_id": OUTSIDER}, supabase=db)
    assert list_exc.value.status_code == 404
    with pytest.raises(HTTPException) as get_exc:
        await get_question(created.id, user={"user_id": OUTSIDER}, supabase=db)
    assert get_exc.value.status_code == 404
    with pytest.raises(HTTPException) as create_exc:
        await create_question(
            uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": OUTSIDER}, supabase=db
        )
    assert create_exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_question_detail_counts_sources() -> None:
    db = FakeDB()
    created = await create_question(
        uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": OWNER}, supabase=db
    )
    db.tables["project_sources"].append(
        {"id": str(uuid.uuid4()), "project_id": PROJECT_ID, "paper_id": "arxiv:1"}
    )
    detail = await get_question(created.id, user={"user_id": VIEWER}, supabase=db)
    assert detail.question.id == created.id
    assert detail.project_source_count == 1
    assert detail.evidence == []
    assert detail.decisions == []


@pytest.mark.asyncio
async def test_editor_updates_viewer_cannot() -> None:
    db = FakeDB()
    created = await create_question(
        uuid.UUID(PROJECT_ID), _body(), request=SimpleNamespace(), user={"user_id": OWNER}, supabase=db
    )
    updated = await update_question(
        created.id,
        QuestionUpdate(status="decided", dataset="D v2 split S (frozen)"),
        request=SimpleNamespace(),
        user={"user_id": EDITOR},
        supabase=db,
    )
    assert updated.status == "decided"
    assert updated.dataset == "D v2 split S (frozen)"

    with pytest.raises(HTTPException) as exc:
        await update_question(
            created.id,
            QuestionUpdate(status="open"),
            request=SimpleNamespace(),
            user={"user_id": VIEWER},
            supabase=db,
        )
    assert exc.value.status_code == 403


def test_constraints_are_bounded() -> None:
    with pytest.raises(ValidationError):
        QuestionCreate(
            decision_text="Q?",
            constraints={f"k{i}": "v" for i in range(25)},
        )
    with pytest.raises(ValidationError):
        QuestionCreate(decision_text="Q?", constraints={"k" * 65: "v"})


def test_target_metric_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        QuestionCreate(
            decision_text="Q?",
            target_metric={"name": "recall", "scale": "fraction", "unit": "x"},  # type: ignore[dict-item]
        )


@pytest.mark.asyncio
async def test_attach_persists_discovered_paper_before_linking() -> None:
    db = FakeDB()
    body = ProjectSourceCreate(
        paper_id="arxiv:2401.00001",
        paper={
            "id": "arxiv:2401.00001",
            "title": "Discovered by live search",
            "abstract": "An abstract discovered at search time.",
            "authors": ["Ada"],
            "url": "https://arxiv.org/abs/2401.00001",
            "published_at": "2024-01-01T00:00:00Z",
        },
    )
    result = await attach_project_source(
        PROJECT_ID, body, user={"user_id": OWNER}, supabase=db
    )
    assert result and result[0]["paper_id"] == "arxiv:2401.00001"
    assert db.tables["papers"][0]["title"] == "Discovered by live search"
    assert len(db.tables["project_sources"]) == 1

    # Re-attaching the same payload is idempotent and never duplicates the paper.
    again = await attach_project_source(
        PROJECT_ID, body, user={"user_id": OWNER}, supabase=db
    )
    assert again
    assert len(db.tables["papers"]) == 1


def test_source_payload_id_must_match() -> None:
    with pytest.raises(ValidationError):
        ProjectSourceCreate(
            paper_id="arxiv:1",
            paper={"id": "arxiv:2", "title": "Mismatch"},
        )


@pytest.mark.asyncio
async def test_attach_unknown_paper_without_payload_404() -> None:
    db = FakeDB()
    with pytest.raises(HTTPException) as exc:
        await attach_project_source(
            PROJECT_ID,
            ProjectSourceCreate(paper_id="arxiv:missing"),
            user={"user_id": OWNER},
            supabase=db,
        )
    assert exc.value.status_code == 404


def test_migration_0035_rls_shape() -> None:
    sql = (ROOT / "supabase" / "migrations" / "0035_research_questions.sql").read_text(
        encoding="utf-8"
    )
    assert "ENABLE ROW LEVEL SECURITY" in sql
    assert "can_access_project(project_id)" in sql
    assert "can_write_project(project_id)" in sql
    assert "created_by = auth.uid()" in sql
    assert "FOR DELETE" not in sql
    assert "GRANT SELECT, INSERT, UPDATE" in sql
    rollback = (
        ROOT / "supabase" / "rollbacks" / "0035_research_questions.sql"
    ).read_text(encoding="utf-8")
    assert "DROP TABLE IF EXISTS public.research_questions" in rollback
