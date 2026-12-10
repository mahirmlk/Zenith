"""Cancellation suppression now lives in services/run_execution (§7)."""
from types import SimpleNamespace

import pytest

from models.schemas import AgentStep, PaperSearchResult
from services import run_execution


class CancelledStore:
    """Fake store whose run is cancelled; finalize records the terminal event."""

    def __init__(self) -> None:
        self.emitted: list[tuple[str, dict]] = []
        self.finalized: list[str] = []

    async def get(self, run_id: str):
        return SimpleNamespace(status="cancelled")

    async def add_event(self, run_id: str, event: str, data: dict):
        self.emitted.append((event, data))

    async def finalize(self, run_id, *, status, results=None, reason=None, event_payload=None):
        self.finalized.append(status)
        if status == "cancelled":
            self.emitted.append(("cancelled", {"run_id": run_id}))
            return True
        if status == "complete":
            self.emitted.append(("result", event_payload or {"papers": results or []}))
            return True
        self.emitted.append(("error", {"error_code": reason or "run_failed"}))
        return True


@pytest.mark.asyncio
async def test_late_orchestrator_result_is_suppressed_after_cancel(monkeypatch):
    store = CancelledStore()

    async def finish_after_cancel(*args, **kwargs):
        return PaperSearchResult(papers=[], run_id="run-1")

    monkeypatch.setattr(run_execution, "run_store", store)
    monkeypatch.setattr(run_execution, "run_orchestrator", finish_after_cancel)
    run_execution._running_tasks["run-1"] = object()

    await run_execution._run_once("run-1", "query", "user-1", None)

    assert store.emitted == [("cancelled", {"run_id": "run-1"})]
    assert store.finalized == ["cancelled"]
    assert "run-1" not in run_execution._running_tasks


@pytest.mark.asyncio
async def test_cancelled_orchestrator_steps_are_not_appended(monkeypatch):
    store = CancelledStore()

    async def emit_then_finish(run_id, query, callback, **kwargs):
        await callback(AgentStep(agent="research", status="complete"))
        return PaperSearchResult(papers=[], run_id=run_id)

    monkeypatch.setattr(run_execution, "run_store", store)
    monkeypatch.setattr(run_execution, "run_orchestrator", emit_then_finish)

    await run_execution._run_once("run-2", "query", "user-1", None)

    assert store.emitted == [("cancelled", {"run_id": "run-2"})]
    assert store.finalized == ["cancelled"]


@pytest.mark.asyncio
async def test_successful_run_finalizes_complete_once(monkeypatch):
    emitted_final: dict = {}

    class RunningStore:
        async def get(self, run_id: str):
            return SimpleNamespace(status="running")

        async def add_event(self, run_id: str, event: str, data: dict):
            pass

        async def finalize(self, run_id, *, status, results=None, reason=None, event_payload=None):
            emitted_final.update(status=status, results=results, payload=event_payload)
            return True

    async def finish(run_id, query, callback, **kwargs):
        return PaperSearchResult(papers=[], run_id=run_id)

    monkeypatch.setattr(run_execution, "run_store", RunningStore())
    monkeypatch.setattr(run_execution, "run_orchestrator", finish)

    await run_execution._run_once("run-3", "query", "user-1", None)

    assert emitted_final["status"] == "complete"
    assert emitted_final["payload"] == {"papers": [], "run_id": "run-3"}
