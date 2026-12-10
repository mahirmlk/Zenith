"""Synthetic demo fixture (experiment-workspace §1): provider-free end-to-end.

All papers, values and the local trial below are invented demonstration
data, labelled synthetic everywhere they surface. The demo walks the real
investigation -> claim -> frozen plan -> imported result path so the
+0.01-gain-misses-the-+0.02-threshold behaviour can be tried without any
provider call.
"""
from typing import Any

from services.evidence_chunks import build_paper_version
from services.experiments import (
    PlanCriteria,
    build_plan_snapshot,
    evaluate_import,
    import_hash,
)
from services.question_investigation import run_investigation

DEMO_PAPERS: list[dict[str, Any]] = [
    {
        "id": "synthetic-demo-dense-a",
        "title": "[Synthetic demo] Dense retrieval for question answering",
        "abstract": (
            "We study dense retrieval for question answering and compare a dual encoder against BM25. "
            "On split S of dataset D version v2 the dense retriever reaches Recall@10 of 0.72 against 0.68 for BM25. "
            "The gain is consistent across encoders."
        ),
        "authors": ["Synthetic Demo"],
        "url": "",
        "published_at": "2023-05-01T00:00:00+00:00",
    },
    {
        "id": "synthetic-demo-dense-b",
        "title": "[Synthetic demo] Reranked dense retrieval",
        "abstract": (
            "We add a large cross encoder reranker on top of dense retrieval. "
            "With reranking on split T of dataset D version v3 the pipeline reaches Recall@10 of 0.81."
        ),
        "authors": ["Synthetic Demo"],
        "url": "",
        "published_at": "2024-02-01T00:00:00+00:00",
    },
    {
        "id": "synthetic-demo-bm25",
        "title": "[Synthetic demo] A careful BM25 baseline",
        "abstract": (
            "We revisit BM25 and report tuned keyword retrieval numbers. "
            "BM25 reaches Recall@10 of 0.68 on split S of dataset D version v2."
        ),
        "authors": ["Synthetic Demo"],
        "url": "",
        "published_at": "2021-01-15T00:00:00+00:00",
    },
]

DEMO_TRIAL_PAYLOAD: dict[str, Any] = {
    "metric": {"name": "recall_at_10", "scale": "fraction", "direction": "higher"},
    "dataset_fingerprint": "demo-subset-v1",
    "split": "S (smaller local subset)",
    "hardware": "16 GB CPU laptop (synthetic demo)",
    "provenance": "Synthetic demo local trial recorded by the demo fixture; not a real measurement.",
    "mode": "proxy",
    "deviations": ["Smaller corpus", "CPU evaluation"],
    "trials": [
        {"candidate_value": 0.70, "baseline_value": 0.69, "peak_ram_gb": 9, "seed": "demo-seed-1"}
    ],
}


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return [data]
    return [item for item in (data or []) if isinstance(item, dict)]


def _row(response: Any) -> dict[str, Any] | None:
    rows = _rows(response)
    return rows[0] if rows else None


async def seed_demo(supabase: Any, *, project_id: str, user_id: str) -> dict[str, Any]:
    """Seed papers, question, investigation claims, frozen plan and demo result."""
    for paper in DEMO_PAPERS:
        await supabase.table("papers").upsert(paper, on_conflict="id", ignore_duplicates=True).execute()
        await build_paper_version(supabase, paper, source_type="synthetic_fixture")
        existing_source = await (
            supabase.table("project_sources")
            .select("id")
            .eq("project_id", project_id)
            .eq("paper_id", paper["id"])
            .maybe_single()
            .execute()
        )
        if _row(existing_source) is None:
            await supabase.table("project_sources").insert(
                {
                    "project_id": project_id,
                    "paper_id": paper["id"],
                    "source_type": "paper",
                    "created_by": user_id,
                }
            ).execute()

    question_response = await supabase.table("research_questions").insert(
        {
            "project_id": project_id,
            "created_by": user_id,
            "decision_text": (
                "Should BM25 be replaced by a dense retriever on a 16 GB CPU laptop? "
                "(Synthetic demo — illustrative numbers only.)"
            ),
            "baseline": "BM25",
            "target_metric": {"name": "recall_at_10", "scale": "fraction", "direction": "higher"},
            "dataset": "D v2 split S",
            "constraints": {"cpu": "16 GB laptop", "peak_ram_gb_max": 12},
            "status": "open",
        }
    ).execute()
    question = _row(question_response)
    if question is None:
        raise RuntimeError("Demo question could not be created")

    await run_investigation(
        supabase, question=question, user_id=user_id, persist=True
    )

    claims_response = await (
        supabase.table("claims")
        .select("*")
        .eq("question_id", str(question["id"]))
        .execute()
    )
    claim_rows = _rows(claims_response)
    dense_claim = next(
        (c for c in claim_rows if c.get("value_numeric") is not None and float(c["value_numeric"]) == 0.72),
        claim_rows[0] if claim_rows else None,
    )
    if dense_claim is None:
        raise RuntimeError("Demo investigation produced no claim to freeze")

    evidence_response = await (
        supabase.table("claim_evidence")
        .select("*")
        .eq("claim_id", str(dense_claim["id"]))
        .execute()
    )
    evidence = [
        {
            "excerpt": str(e.get("excerpt") or ""),
            "locator": e.get("locator") or {},
            "chunk_id": str(e.get("chunk_id") or ""),
            "relation": str(e.get("relation") or "supports"),
        }
        for e in _rows(evidence_response)
    ]

    snapshot = build_plan_snapshot(
        question=question,
        claim=dense_claim,
        evidence=evidence,
        plan_revision="plan-v1 (synthetic demo)",
        mode="proxy",
        criteria=PlanCriteria(min_absolute_gain=0.02, peak_ram_gb_exclusive_max=12),
        dataset_revision="demo-subset-v1",
        deviations=["Smaller corpus", "CPU evaluation"],
        steps=None,
        extra_unknowns=["Published peak RAM"],
    )
    plan_response = await supabase.table("experiment_plans").insert(
        {
            "question_id": str(question["id"]),
            "claim_id": str(dense_claim["id"]),
            "revision_no": 1,
            "plan_revision": snapshot["plan_revision"],
            "frozen_snapshot": snapshot,
            "mode": "proxy",
            "criteria": snapshot["criteria"],
            "created_by": user_id,
        }
    ).execute()
    plan = _row(plan_response)
    if plan is None:
        raise RuntimeError("Demo plan could not be frozen")

    evaluation = evaluate_import(snapshot, DEMO_TRIAL_PAYLOAD)
    result_response = await supabase.table("experiment_results").insert(
        {
            "plan_id": str(plan["id"]),
            "question_id": str(question["id"]),
            "import_hash": import_hash(DEMO_TRIAL_PAYLOAD),
            "payload": DEMO_TRIAL_PAYLOAD,
            "evaluation": evaluation,
            "mode": "proxy",
            "created_by": user_id,
        }
    ).execute()
    result_row = _row(result_response)

    return {
        "question_id": str(question["id"]),
        "plan_id": str(plan["id"]),
        "result_id": str(result_row["id"]) if result_row else None,
        "outcome": evaluation.get("outcome"),
        "mean_gain": evaluation.get("mean_gain"),
        "synthetic": True,
    }
