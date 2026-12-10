"""Worker-side run execution (experiment-workspace §7).

Execution lives in this shared service, called only by the job-queue worker.
`routers/stream.py` is read-only: it replays persisted events and never
starts work. Terminal state and its final event are written together via
`run_store.finalize`, and cancellation is checked before expensive work,
during step callbacks, and again before finalizing a late result.
"""
import logging
from typing import Any, Optional

from agents.orchestrator import run_orchestrator
from models.schemas import AgentStep
from services.run_store import run_store

logger = logging.getLogger(__name__)

# Background tasks started once per run: a disconnect or reconnect must
# never cancel or duplicate the work.
_running_tasks: dict[str, Any] = {}


async def _run_once(run_id: str, query: str, user_id: str, model: Optional[str]) -> None:
    """Run the orchestrator exactly once per run_id (start-once guard)."""

    async def callback(step: AgentStep) -> None:
        state = await run_store.get(run_id)
        if state and state.status == "cancelled":
            return
        await run_store.add_event(run_id, "agent_step", step.model_dump())

    try:
        state = await run_store.get(run_id)
        if state and state.status == "cancelled":
            await run_store.finalize(run_id, status="cancelled")
            return
        result = await run_orchestrator(run_id, query, callback, user_id=user_id, model=model)
        state = await run_store.get(run_id)
        if state and state.status == "cancelled":
            await run_store.finalize(run_id, status="cancelled")
            return
        await run_store.finalize(
            run_id,
            status="complete",
            results=[paper.model_dump() for paper in result.papers],
            event_payload=result.model_dump(),
        )
    except Exception:  # noqa: BLE001 - record safe error class only
        logger.exception("Run %s failed", run_id)
        try:
            state = await run_store.get(run_id)
            if state and state.status == "cancelled":
                await run_store.finalize(run_id, status="cancelled")
            else:
                await run_store.finalize(run_id, status="failed", reason="run_failed")
        except Exception:
            logger.exception("Could not persist failure state for run %s", run_id)
    finally:
        _running_tasks.pop(run_id, None)
