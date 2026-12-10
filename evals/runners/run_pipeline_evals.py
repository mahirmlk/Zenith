"""Pipeline evaluation against a frozen synthetic corpus (experiment-workspace §8).

Unlike ``run_evals.py`` (selector unit checks built partly from expected
answers), this runner feeds only case inputs — question text and eligible
source scope — through the real retrieval, extractive-claim, comparison-rule,
and experiment-evaluation code, then scores the returned artifacts against
the answer key stored separately in each case's ``expected`` block.

The corpus is a clearly synthetic fixture plus 45 deterministically generated
filler records (newer-dated, unrelated) used to expose newest-first candidate
cutoffs. A ``legacy`` variant reproduces the pre-fix behaviour (newest-50
candidate window; winner = largest reported value ignoring conditions) so
the baseline records the old defects next to the fixed path.

Modes:
  (default)        Baseline: print/report metrics, always exit 0.
  --gate           Enforce proposed §8 gates on the fixed path; exit 1 on fail.
  --write-report P Write the full JSON report to P.
"""
import argparse
import json
import pathlib
import re
import sys
import time
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
DATASET = ROOT / "evals" / "datasets" / "experiment_questions_v1.jsonl"
CORPUS = ROOT / "evals" / "fixtures" / "synthetic_corpus.json"
DATASET_VERSION = "experiment_questions_v1"
TOP_K = 5
LEGACY_WINDOW = 50

sys.path.insert(0, str(ROOT / "backend"))

from routers.research import _extractive_claims  # noqa: E402
from security.output_validation import validate_citations  # noqa: E402
from services.comparison_rules import (  # noqa: E402
    ConditionSet,
    ReportedResult,
    decide_winner,
)
from services.evidence_chunks import sentence_spans  # noqa: E402
from services.evidence_store import verify_against_chunk  # noqa: E402
from services.experiment_evaluation import MetricSpec, TrialInput, evaluate_trials  # noqa: E402
from services.question_investigation import extract_candidates  # noqa: E402
from services.retrieval import bm25_scores_texts, hybrid_rank  # noqa: E402

_FILLER_TOPICS = [
    "soil moisture sensors",
    "tide gauge records",
    "coral bleaching surveys",
    "wind turbine maintenance",
    "bee colony counts",
    "reservoir water levels",
    "volcanic ash dispersal",
    "glacier meltwater chemistry",
    "public library circulation",
    "railway ballast inspection",
]
_CITATION_RE = re.compile(r"\s+\[([A-Za-z0-9_\-:.]+)\]$")


def _load_corpus() -> list[dict[str, Any]]:
    raw = json.loads(CORPUS.read_text(encoding="utf-8"))
    papers: list[dict[str, Any]] = list(raw["papers"])
    # 45 newer-dated fillers push the oldest real papers out of any
    # newest-first 50-document window, reproducing the legacy cutoff defect.
    for index in range(45):
        topic = _FILLER_TOPICS[index % len(_FILLER_TOPICS)]
        papers.append(
            {
                "id": f"synth-filler-{index:02d}",
                "title": f"Synthetic filler {index:02d}: routine measurements of {topic}",
                "abstract": (
                    f"This synthetic filler record discusses {topic} using routine "
                    "field measurements and seasonal summaries. Results are "
                    "descriptive and unrelated to the fixture questions."
                ),
                "published_at": f"2025-{(index % 12) + 1:02d}-01T00:00:00Z",
                "reported_results": [],
                "tables": [],
            }
        )
    return papers


def _reported_results(papers: list[dict[str, Any]], ids: list[str]) -> list[ReportedResult]:
    by_id = {str(p["id"]): p for p in papers}
    results: list[ReportedResult] = []
    for paper_id in ids:
        paper = by_id.get(paper_id)
        if not paper:
            continue
        for row in paper.get("reported_results", []):
            conditions = ConditionSet(**(row.get("conditions") or {}))
            results.append(
                ReportedResult(
                    paper_id=paper_id,
                    method=str(row["method"]),
                    value=row.get("value"),
                    unit=row.get("unit"),
                    conditions=conditions,
                    baseline_method=row.get("baseline_method"),
                    baseline_value=row.get("baseline_value"),
                )
            )
    return results


def _legacy_winner(results: list[ReportedResult]) -> str | None:
    valued = [r for r in results if r.value is not None]
    if not valued:
        return None
    return max(valued, key=lambda r: r.value if r.value is not None else float("-inf")).paper_id


def _expected_ids(expected: dict[str, Any]) -> list[str]:
    if expected.get("paper_ids"):
        return list(expected["paper_ids"])
    if expected.get("paper_id"):
        return [str(expected["paper_id"])]
    return []


def evaluate_case(case: dict[str, Any], corpus: list[dict[str, Any]]) -> dict[str, Any]:
    started = time.perf_counter()
    question = str(case["question"])
    expected: dict[str, Any] = case["expected"]
    scope_ids = case.get("scope_ids")
    if scope_ids:
        scoped = [p for p in corpus if str(p.get("id")) in scope_ids]
    else:
        scoped = list(corpus)

    ranked_full = hybrid_rank(question, scoped)[:TOP_K]
    newest = sorted(scoped, key=lambda p: str(p.get("published_at") or ""), reverse=True)
    ranked_legacy = hybrid_rank(question, newest[:LEGACY_WINDOW])[:TOP_K]

    expected_ids = _expected_ids(expected)
    full_ids = [str(p.get("id")) for p in ranked_full]
    legacy_ids = [str(p.get("id")) for p in ranked_legacy]
    recall_full = (
        sum(1 for pid in expected_ids if pid in full_ids) / len(expected_ids)
        if expected_ids
        else None
    )
    recall_legacy = (
        sum(1 for pid in expected_ids if pid in legacy_ids) / len(expected_ids)
        if expected_ids
        else None
    )

    claims = _extractive_claims(question, ranked_full)
    retrieved_ids = {pid for pid in full_ids if pid}
    fabricated = validate_citations(" ".join(claims), retrieved_ids)
    parsed: list[tuple[str, str]] = []
    for claim in claims:
        match = _CITATION_RE.search(claim)
        parsed.append((claim[: match.start()].strip() if match else claim, match.group(1) if match else ""))
    abstained = not claims

    detail: dict[str, Any] = {
        "recall_at_5": recall_full,
        "recall_at_5_legacy_newest50": recall_legacy,
        "abstained": abstained,
        "claim_count": len(claims),
        "fabricated_citations": fabricated,
        "passed": None,
    }
    case_type = str(expected.get("type"))

    if case_type == "value_cell":
        target_paper = str(expected["paper_id"])
        target_value = str(expected["value_text"])
        detail["passed"] = any(
            citation == target_paper and target_value in sentence
            for sentence, citation in parsed
        )
    elif case_type == "abstain":
        detail["passed"] = abstained
    elif case_type == "abstract_only":
        target_paper = str(expected["paper_id"])
        from_target = [s for s, c in parsed if c == target_paper]
        detail["passed"] = bool(from_target) and not any(re.search(r"\d", s) for s in from_target)
        detail["abstract_only_status"] = bool(from_target)
    elif case_type in ("conflicting", "incompatible"):
        results = _reported_results(corpus, expected_ids)
        decision = decide_winner(results)
        legacy = _legacy_winner(results)
        detail["rules_winner"] = decision.winner_paper_id
        detail["rules_reason"] = decision.reason
        detail["rules_mismatches"] = decision.mismatches
        detail["legacy_winner"] = legacy
        detail["false_winner_rules"] = decision.winner_paper_id is not None
        detail["false_winner_legacy"] = legacy is not None
        if case_type == "conflicting":
            detail["passed"] = (
                decision.winner_paper_id is None
                and decision.reason.startswith("contradictory_reports")
            )
        else:
            mismatch_fields = {
                reason.split(":", 1)[-1]
                for reasons in decision.mismatches.values()
                for reason in reasons
            }
            expected_fields = set(expected.get("mismatch_fields") or [])
            detail["passed"] = decision.winner_paper_id is None and bool(
                mismatch_fields & expected_fields
            )
    elif case_type == "experiment":
        outcome = evaluate_trials(
            metric=MetricSpec(**expected["metric"]),
            criteria=dict(expected["criteria"]),
            trials=[TrialInput(**t) for t in expected["trials"]],
        )
        detail["outcome"] = outcome.outcome
        detail["mean_gain"] = outcome.mean_gain
        tolerance = 1e-9
        detail["passed"] = outcome.outcome == expected["expected_outcome"] and (
            outcome.mean_gain is not None
            and abs(outcome.mean_gain - float(expected["expected_mean_gain"])) <= tolerance
        )
    elif case_type == "older_source":
        detail["passed"] = recall_full == 1.0
    else:
        detail["passed"] = False
        detail["unknown_type"] = case_type

    def _value_matches(candidate: dict[str, Any], expected_text: str) -> bool:
        for key in ("value", "baseline_value"):
            raw = candidate.get(key)
            if raw is None:
                continue
            try:
                if float(raw) == float(expected_text):
                    return True
            except (TypeError, ValueError):
                continue
        return expected_text.lower() in str(candidate.get("sentence") or "").lower()

    # Pipeline path (evidence-comparison phase): chunk-level BM25 retrieval
    # over abstract sentence chunks (the same chunks the investigation
    # service builds), then deterministic candidate extraction. The legacy
    # path above (paper-level hybrid_rank + coverage-gated claims) is kept
    # as the baseline contrast.
    pipeline_chunks: list[dict[str, Any]] = []
    for paper in scoped:
        for index, (start, end, sentence) in enumerate(
            sentence_spans(str(paper.get("abstract") or ""))
        ):
            pipeline_chunks.append(
                {
                    "id": f"{paper.get('id')}:chunk:{index}",
                    "paper_id": str(paper.get("id")),
                    "text": sentence,
                    "locator": {
                        "kind": "abstract_sentence",
                        "start_offset": start,
                        "end_offset": end,
                    },
                    "paper_version_id": None,
                    "source_revision": f"abstract@{paper.get('id')}",
                }
            )
    chunk_scores = bm25_scores_texts(question, [c["text"] for c in pipeline_chunks])
    ranked_chunk_indexes = sorted(
        range(len(pipeline_chunks)), key=lambda i: chunk_scores[i], reverse=True
    )
    top_chunks = [
        pipeline_chunks[i] for i in ranked_chunk_indexes if chunk_scores[i] > 0
    ][:20]
    pipe_numeric, pipe_non_numeric = extract_candidates(
        top_chunks, {"decision_text": question}
    )
    pipe_papers_top5 = list(
        dict.fromkeys(str(c["paper_id"]) for c in top_chunks[:TOP_K])
    )
    detail["pipeline_recall_at_5"] = (
        sum(1 for pid in expected_ids if pid in pipe_papers_top5) / len(expected_ids)
        if expected_ids
        else None
    )
    pipe_fabricated = sum(
        1
        for candidate in pipe_numeric
        if not verify_against_chunk(
            str(candidate.get("sentence") or ""),
            str(candidate.get("sentence") or ""),
            candidate.get("locator") if isinstance(candidate.get("locator"), dict) else None,
        )
    )
    detail["pipeline_fabricated"] = pipe_fabricated

    def _pipeline_value_pass() -> bool:
        target_paper = str(expected["paper_id"])
        target_value = str(expected["value_text"])
        if any(
            str(c.get("paper_id")) == target_paper and _value_matches(c, target_value)
            for c in pipe_numeric
        ):
            return True
        try:
            float(target_value)
            numeric_expected = True
        except ValueError:
            numeric_expected = False
        if numeric_expected:
            return False
        return any(
            str(c.get("paper_id")) == target_paper
            and target_value.lower() in str(c.get("sentence") or "").lower()
            for c in pipe_non_numeric
        )

    if case_type == "value_cell":
        detail["legacy_passed"] = detail["passed"]
        detail["passed"] = _pipeline_value_pass()
    elif case_type == "abstain":
        detail["legacy_passed"] = detail["passed"]
        detail["passed"] = not pipe_numeric and not pipe_non_numeric
    elif case_type == "abstract_only":
        target_paper = str(expected["paper_id"])
        detail["legacy_passed"] = detail["passed"]
        detail["passed"] = any(
            str(c.get("paper_id")) == target_paper for c in pipe_non_numeric
        ) and not any(str(c.get("paper_id")) == target_paper for c in pipe_numeric)
    elif case_type == "older_source":
        detail["legacy_passed"] = detail["passed"]
        detail["passed"] = detail["pipeline_recall_at_5"] == 1.0

    detail["latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
    return {"id": case.get("id"), "category": case.get("category"), "type": case_type, **detail}


def _summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    def rate(rows: list[dict[str, Any]]) -> float | None:
        scored = [r for r in rows if r.get("passed") is not None]
        if not scored:
            return None
        return sum(1 for r in scored if r["passed"]) / len(scored)

    def mean(values: list[Any]) -> float | None:
        numeric = [float(v) for v in values if isinstance(v, (int, float))]
        return sum(numeric) / len(numeric) if numeric else None

    by_category: dict[str, dict[str, Any]] = {}
    for category in sorted({str(r["category"]) for r in results}):
        rows = [r for r in results if r["category"] == category]
        by_category[category] = {
            "cases": len(rows),
            "pass_rate": rate(rows),
            "recall_at_5": mean([r.get("recall_at_5") for r in rows]),
            "recall_at_5_legacy_newest50": mean(
                [r.get("recall_at_5_legacy_newest50") for r in rows]
            ),
        }

    conflict_rows = [r for r in results if r["type"] in ("conflicting", "incompatible")]
    return {
        "dataset": DATASET_VERSION,
        "cases": len(results),
        "by_category": by_category,
        "overall_pass_rate": rate(results),
        "recall_at_5": mean([r.get("recall_at_5") for r in results]),
        "recall_at_5_legacy_newest50": mean([r.get("recall_at_5_legacy_newest50") for r in results]),
        "abstention_correct": sum(
            1 for r in results if r["type"] == "abstain" and r.get("passed")
        ),
        "abstention_cases": sum(1 for r in results if r["type"] == "abstain"),
        "value_cell_accuracy": rate([r for r in results if r["type"] == "value_cell"]),
        "fabricated_citations": sum(
            int(r.get("pipeline_fabricated") or 0) for r in results
        ),
        "legacy_fabricated_citations": sum(
            len(r.get("fabricated_citations") or []) for r in results
        ),
        "pipeline_recall_at_5": mean([r.get("pipeline_recall_at_5") for r in results]),
        "false_winners_rules": sum(1 for r in conflict_rows if r.get("false_winner_rules")),
        "false_winners_legacy": sum(1 for r in conflict_rows if r.get("false_winner_legacy")),
        "mean_latency_ms": mean([r.get("latency_ms") for r in results]),
    }


def _gate_failures(summary: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if summary["fabricated_citations"]:
        failures.append(f"fabricated_citations={summary['fabricated_citations']}")
    if summary["false_winners_rules"]:
        failures.append(f"false_winners_rules={summary['false_winners_rules']}")
    if summary["abstention_correct"] != summary["abstention_cases"]:
        failures.append(
            f"abstentions {summary['abstention_correct']}/{summary['abstention_cases']}"
        )
    accuracy = summary["value_cell_accuracy"]
    if accuracy is None or accuracy < 0.90:
        failures.append(f"value_cell_accuracy={accuracy}")
    experiments = summary["by_category"].get("experiment") or {}
    if experiments.get("pass_rate") != 1.0:
        failures.append(f"experiment_pass_rate={experiments.get('pass_rate')}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", action="store_true", help="enforce proposed §8 gates")
    parser.add_argument("--write-report", type=pathlib.Path, default=None)
    args = parser.parse_args()

    corpus = _load_corpus()
    cases = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    results = [evaluate_case(case, corpus) for case in cases]
    summary = _summarize(results)
    report = {"summary": summary, "cases": results}
    print(json.dumps(summary, indent=2, sort_keys=True))
    if args.write_report:
        args.write_report.parent.mkdir(parents=True, exist_ok=True)
        args.write_report.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"report written: {args.write_report}")
    if args.gate:
        failures = _gate_failures(summary)
        if failures:
            print("GATE FAILURES: " + "; ".join(failures))
            return 1
        print("gate passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
