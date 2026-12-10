"""Experiment decisions tests (experiment-workspace §5): offline fakes."""
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from routers.experiments import (
    DecisionCreate,
    PlanCreate,
    create_decision,
    create_plan,
    export_plan,
    import_result,
    list_plans,
)
from services.demo_fixture import seed_demo
from tests.test_evidence_comparison import (
    EDITOR,
    OWNER,
    OUTSIDER,
    PROJECT_ID,
    VIEWER,
    FakeDB,
)

ROOT = Path(__file__).resolve().parents[2]
REQ = SimpleNamespace()


class FakeRequest:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    async def json(self) -> dict:
        return self._payload


def _demo_payload() -> dict:
    return {
        "metric": {"name": "recall_at_10", "scale": "fraction", "direction": "higher"},
        "dataset_fingerprint": "fp-1",
        "split": "S",
        "hardware": "16 GB CPU laptop",
        "provenance": "manual local run",
        "mode": "exact",
        "deviations": [],
        "trials": [
            {"candidate_value": 0.75, "baseline_value": 0.69, "peak_ram_gb": 8, "seed": "s1"}
        ],
    }


@pytest.mark.asyncio
async def test_demo_end_to_end_gain_misses_threshold() -> None:
    db = FakeDB()
    seeded = await seed_demo(db, project_id=PROJECT_ID, user_id=OWNER)
    assert seeded["synthetic"] is True
    assert seeded["outcome"] == "fail"
    assert abs(float(seeded["mean_gain"]) - 0.01) < 1e-9

    plan = db.tables["experiment_plans"][0]
    assert plan["frozen_snapshot"]["criteria"] == {
        "min_absolute_gain": 0.02,
        "peak_ram_gb_exclusive_max": 12,
    }
    assert plan["frozen_snapshot"]["schema_version"] == 1
    assert plan["frozen_snapshot"]["reproduction_claimed"] is False
    assert db.tables["claims"]
    results = db.tables["experiment_results"]
    assert results and results[0]["evaluation"]["outcome"] == "fail"


@pytest.mark.asyncio
async def test_plan_freeze_export_json_and_markdown() -> None:
    db = FakeDB()
    seeded = await seed_demo(db, project_id=PROJECT_ID, user_id=OWNER)
    plan_id = uuid.UUID(seeded["plan_id"])
    question_id = uuid.UUID(seeded["question_id"])

    plans = await list_plans(question_id, user={"user_id": VIEWER}, supabase=db)
    assert len(plans) == 1

    json_response = await export_plan(
        plan_id, export_format="json", user={"user_id": VIEWER}, supabase=db
    )
    exported = json.loads(json_response.body.decode("utf-8"))
    assert exported == db.tables["experiment_plans"][0]["frozen_snapshot"]
    assert exported["claim_id"]

    md_response = await export_plan(
        plan_id, export_format="md", user={"user_id": VIEWER}, supabase=db
    )
    markdown = md_response.body.decode("utf-8")
    assert "0.72" in markdown
    assert "user-measured" in markdown.lower()
    assert "Outcome: fail" in markdown

    with pytest.raises(HTTPException) as outsider_exc:
        await export_plan(plan_id, export_format="json", user={"user_id": OUTSIDER}, supabase=db)
    assert outsider_exc.value.status_code == 404


@pytest.mark.asyncio
async def test_plan_revisions_increment_and_viewer_cannot_freeze() -> None:
    db = FakeDB()
    seeded = await seed_demo(db, project_id=PROJECT_ID, user_id=OWNER)
    question_id = uuid.UUID(seeded["question_id"])
    claim_id = uuid.UUID(str(db.tables["claims"][0]["id"]))

    with pytest.raises(HTTPException) as viewer_exc:
        await create_plan(
            question_id,
            PlanCreate(claim_id=claim_id, criteria={"min_absolute_gain": 0.03}),  # type: ignore[arg-type]
            request=REQ,  # type: ignore[arg-type]
            user={"user_id": VIEWER},
            supabase=db,
        )
    assert viewer_exc.value.status_code == 403

    created = await create_plan(
        question_id,
        PlanCreate(
            claim_id=claim_id,
            mode="proxy",
            criteria={"min_absolute_gain": 0.03, "peak_ram_gb_exclusive_max": 10},  # type: ignore[arg-type]
            dataset_revision="local-v1",
            deviations=["Smaller corpus"],
        ),
        request=REQ,  # type: ignore[arg-type]
        user={"user_id": EDITOR},
        supabase=db,
    )
    assert created["revision_no"] == 2
    assert created["frozen_snapshot"]["plan_revision"] == "plan-v2"


@pytest.mark.asyncio
async def test_import_pass_duplicate_and_unit_mismatch() -> None:
    db = FakeDB()
    seeded = await seed_demo(db, project_id=PROJECT_ID, user_id=OWNER)
    plan_id = uuid.UUID(seeded["plan_id"])

    imported = await import_result(
        plan_id, FakeRequest(_demo_payload()),  # type: ignore[arg-type]
        user={"user_id": OWNER}, supabase=db,
    )
    assert imported["evaluation"]["outcome"] == "pass"

    with pytest.raises(HTTPException) as dup_exc:
        await import_result(
            plan_id, FakeRequest(_demo_payload()),  # type: ignore[arg-type]
            user={"user_id": OWNER}, supabase=db,
        )
    assert dup_exc.value.status_code == 409

    bad_unit = _demo_payload()
    bad_unit["metric"] = {"name": "recall_at_10", "scale": "percent", "direction": "higher"}
    bad_unit["trials"] = [
        {"candidate_value": 0.8, "baseline_value": 0.7, "peak_ram_gb": 8, "seed": "s2"}
    ]
    with pytest.raises(HTTPException) as unit_exc:
        await import_result(
            plan_id, FakeRequest(bad_unit),  # type: ignore[arg-type]
            user={"user_id": OWNER}, supabase=db,
        )
    assert unit_exc.value.status_code == 422
    assert "unit mismatch" in str(unit_exc.value.detail)


@pytest.mark.asyncio
async def test_import_missing_ram_is_inconclusive_not_rejected() -> None:
    db = FakeDB()
    seeded = await seed_demo(db, project_id=PROJECT_ID, user_id=OWNER)
    plan_id = uuid.UUID(seeded["plan_id"])
    payload = _demo_payload()
    payload["trials"] = [
        {"candidate_value": 0.8, "baseline_value": 0.7, "peak_ram_gb": None, "seed": "s9"}
    ]
    imported = await import_result(
        plan_id, FakeRequest(payload),  # type: ignore[arg-type]
        user={"user_id": OWNER}, supabase=db,
    )
    assert imported["evaluation"]["outcome"] == "inconclusive"
    assert "peak_ram_gb_unreported" in imported["evaluation"]["missing"]


@pytest.mark.asyncio
async def test_decision_flow_and_question_status() -> None:
    db = FakeDB()
    seeded = await seed_demo(db, project_id=PROJECT_ID, user_id=OWNER)
    question_id = uuid.UUID(seeded["question_id"])
    plan_id = uuid.UUID(seeded["plan_id"])
    result_id = uuid.UUID(str(seeded["result_id"]))

    deferred = await create_decision(
        question_id,
        DecisionCreate(verdict="defer", reason="Need a larger local run first.", plan_id=plan_id, result_id=result_id),
        request=REQ,  # type: ignore[arg-type]
        user={"user_id": EDITOR},
        supabase=db,
    )
    assert deferred["verdict"] == "defer"
    assert db.tables["research_questions"][0]["status"] == "open"

    adopted = await create_decision(
        question_id,
        DecisionCreate(verdict="adopt", reason="Gain and RAM both pass on the frozen rule.", plan_id=plan_id),
        request=REQ,  # type: ignore[arg-type]
        user={"user_id": OWNER},
        supabase=db,
    )
    assert adopted["verdict"] == "adopt"
    assert db.tables["research_questions"][0]["status"] == "decided"
    # Earlier decision is preserved, never rewritten.
    assert [d["verdict"] for d in db.tables["decisions"]] == ["defer", "adopt"]


def test_migration_0038_immutable_shape() -> None:
    sql = (ROOT / "supabase" / "migrations" / "0038_experiment_decisions.sql").read_text(
        encoding="utf-8"
    )
    for fragment in (
        "CREATE TABLE IF NOT EXISTS public.experiment_plans",
        "CREATE TABLE IF NOT EXISTS public.experiment_results",
        "CREATE TABLE IF NOT EXISTS public.decisions",
        "reject_immutable_mutation",
        "BEFORE UPDATE OR DELETE",
        "UNIQUE (plan_id, import_hash)",
        "REVOKE INSERT, UPDATE, DELETE",
    ):
        assert fragment in sql, fragment
    rollback = (
        ROOT / "supabase" / "rollbacks" / "0038_experiment_decisions.sql"
    ).read_text(encoding="utf-8")
    assert "DROP TABLE IF EXISTS public.decisions" in rollback
