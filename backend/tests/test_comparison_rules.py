"""Deterministic comparison rules (experiment-workspace §4.5)."""
import pytest

from services.comparison_rules import (
    ConditionSet,
    ReportedResult,
    condition_mismatches,
    decide_winner,
)


def _conditions(**overrides):  # type: ignore[no-untyped-def]
    base = {
        "task": "qa-retrieval",
        "dataset": "D",
        "dataset_version": "v2",
        "split": "S",
        "metric_name": "recall_at_10",
        "metric_scale": "fraction",
        "metric_direction": "higher",
        "protocol": "standard",
    }
    base.update(overrides)
    return ConditionSet(**base)


def test_matched_conditions_with_matched_baseline_declares_winner() -> None:
    dense = ReportedResult(
        "dense", "DenseRetr", 0.72, "fraction", _conditions(), "BM25", 0.68
    )
    bm25 = ReportedResult("bm25", "BM25", 0.68, "fraction", _conditions())
    decision = decide_winner([dense, bm25])
    assert decision.winner_paper_id == "dense"
    assert decision.winner_method == "DenseRetr"
    assert decision.comparable_paper_ids == ["dense", "bm25"]


def test_split_mismatch_blocks_winner_and_reports_reason() -> None:
    dense = ReportedResult(
        "dense", "DenseRetr", 0.81, "fraction",
        _conditions(split="T", dataset_version="v3", protocol="reranked"), "BM25", 0.70,
    )
    bm25 = ReportedResult("bm25", "BM25", 0.68, "fraction", _conditions())
    decision = decide_winner([dense, bm25])
    assert decision.winner_paper_id is None
    assert "mismatch:split" in decision.mismatches["bm25"]


def test_missing_condition_is_reported_not_silently_compared() -> None:
    left = _conditions()
    right = _conditions(split=None)
    assert condition_mismatches(left, right) == ["missing:split"]


def test_contradictory_reports_yield_no_winner() -> None:
    x_wins = ReportedResult("a", "X", 0.75, "fraction", _conditions(), "Y", 0.71)
    y_wins = ReportedResult("b", "Y", 0.78, "fraction", _conditions(), "X", 0.74)
    decision = decide_winner([x_wins, y_wins])
    assert decision.winner_paper_id is None
    assert decision.reason.startswith("contradictory_reports")


def test_winner_without_matched_baseline_is_withheld() -> None:
    lone_best = ReportedResult("a", "X", 0.9, "fraction", _conditions())
    other = ReportedResult("b", "Y", 0.8, "fraction", _conditions())
    decision = decide_winner([lone_best, other])
    assert decision.winner_paper_id is None
    assert decision.reason == "winner_without_matched_baseline"


def test_lower_is_better_direction() -> None:
    conditions = _conditions(
        metric_name="median_latency", metric_scale="ms", metric_direction="lower"
    )
    fast = ReportedResult("a", "BM25", 90, "ms", conditions, "Dense", 240)
    slow = ReportedResult("b", "Dense", 240, "ms", conditions)
    decision = decide_winner([slow, fast])
    assert decision.winner_paper_id == "a"


def test_no_values_yields_no_winner() -> None:
    decision = decide_winner([ReportedResult("a", "X", None, "fraction", _conditions())])
    assert decision.winner_paper_id is None
    assert decision.reason == "no_reported_values"


def test_compute_difference_blocks_comparability() -> None:
    left = _conditions(compute="cpu-16gb")
    right = _conditions(compute="gpu-a100")
    assert condition_mismatches(left, right) == ["mismatch:compute"]


@pytest.mark.parametrize("field_name", ["task", "dataset", "metric_name", "protocol"])
def test_each_required_field_mismatch_is_named(field_name: str) -> None:
    left = _conditions()
    right = _conditions(**{field_name: "different"})
    assert f"mismatch:{field_name}" in condition_mismatches(left, right)
