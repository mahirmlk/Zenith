"""Deterministic comparability rules for reported results (experiment-workspace §4.5).

A winner may only be declared inside a group of results whose task, dataset,
dataset version, split, metric name/scale, and evaluation protocol all match,
and only when the improvement is backed by a matched baseline reported under
those same conditions. Contradictory orderings reported under matched
conditions yield no winner. This module is pure and provider-free; the model
may only explain the verdicts computed here.
"""
from dataclasses import dataclass, field
from typing import Literal

MetricDirection = Literal["higher", "lower"]

#: Condition fields that must be present and equal for two results to be
#: comparable. A field missing on either side makes the pair incomparable
#: with an explicit "missing:<field>" reason rather than a silent pass.
REQUIRED_CONDITION_FIELDS = (
    "task",
    "dataset",
    "dataset_version",
    "split",
    "metric_name",
    "metric_scale",
    "metric_direction",
    "protocol",
)

#: Resource conditions are reported when known. A difference blocks
#: comparability; an unknown on either side is surfaced as a note but does
#: not by itself block comparing the reported metric values.
RESOURCE_CONDITION_FIELDS = ("compute",)


@dataclass(frozen=True)
class ConditionSet:
    task: str | None = None
    dataset: str | None = None
    dataset_version: str | None = None
    split: str | None = None
    metric_name: str | None = None
    metric_scale: str | None = None
    metric_direction: MetricDirection | None = None
    protocol: str | None = None
    compute: str | None = None

    def signature(self) -> tuple[str | None, ...]:
        return (
            self.task,
            self.dataset,
            self.dataset_version,
            self.split,
            self.metric_name,
            self.metric_scale,
            self.metric_direction,
            self.protocol,
        )


@dataclass(frozen=True)
class ReportedResult:
    paper_id: str
    method: str
    value: float | None
    unit: str | None = None
    conditions: ConditionSet = field(default_factory=ConditionSet)
    baseline_method: str | None = None
    baseline_value: float | None = None


@dataclass(frozen=True)
class WinnerDecision:
    winner_paper_id: str | None
    winner_method: str | None
    reason: str
    comparable_paper_ids: list[str] = field(default_factory=list)
    mismatches: dict[str, list[str]] = field(default_factory=dict)


def condition_mismatches(a: ConditionSet, b: ConditionSet) -> list[str]:
    """Return reasons two condition sets are not comparable (empty = comparable)."""
    reasons: list[str] = []
    for name in REQUIRED_CONDITION_FIELDS:
        left = getattr(a, name)
        right = getattr(b, name)
        if left is None or right is None:
            reasons.append(f"missing:{name}")
        elif left != right:
            reasons.append(f"mismatch:{name}")
    for name in RESOURCE_CONDITION_FIELDS:
        left = getattr(a, name)
        right = getattr(b, name)
        if left is not None and right is not None and left != right:
            reasons.append(f"mismatch:{name}")
    return reasons


def _is_better(value: float, other: float, direction: MetricDirection | None) -> bool:
    if direction == "lower":
        return value < other
    return value > other


def _beats_relations(
    group: list[ReportedResult],
) -> dict[tuple[str, str], str]:
    """Map (winner_method, loser_method) -> paper_id from claimed improvements."""
    relations: dict[tuple[str, str], str] = {}
    for result in group:
        if (
            result.value is None
            or result.baseline_method is None
            or result.baseline_value is None
            or result.baseline_method == result.method
        ):
            continue
        direction = result.conditions.metric_direction
        if _is_better(result.value, result.baseline_value, direction):
            relations[(result.method, result.baseline_method)] = result.paper_id
    return relations


def _has_matched_baseline(result: ReportedResult, group: list[ReportedResult]) -> bool:
    """True when the result's improvement claim is anchored in the same group."""
    if result.baseline_method is None or result.baseline_value is None:
        return False
    return any(
        other.method == result.baseline_method and other.value is not None
        for other in group
    )


def decide_winner(results: list[ReportedResult]) -> WinnerDecision:
    """Declare a winner only under matched conditions with a matched baseline.

    Results are grouped by required-condition signature. Within the group
    containing the best value, a winner requires (a) at least one other
    result in the group, (b) a matched baseline for the leading method, and
    (c) no contradictory ordering reported under the same conditions.
    Everything else returns ``winner_paper_id=None`` with the reason.
    """
    valued = [r for r in results if r.value is not None]
    if not valued:
        return WinnerDecision(None, None, "no_reported_values")

    def group_key(result: ReportedResult) -> tuple[str | None, ...]:
        return result.conditions.signature()

    groups: dict[tuple[str | None, ...], list[ReportedResult]] = {}
    for result in valued:
        groups.setdefault(group_key(result), []).append(result)

    # The only group that can produce a winner is the one holding the best
    # value under its own direction; groups are still reported for mismatches.
    def best_of(group: list[ReportedResult]) -> ReportedResult:
        direction = group[0].conditions.metric_direction
        if direction == "lower":
            return min(group, key=lambda r: r.value if r.value is not None else float("inf"))
        return max(group, key=lambda r: r.value if r.value is not None else float("-inf"))

    mismatches: dict[str, list[str]] = {}
    best_overall: ReportedResult | None = None
    best_group: list[ReportedResult] = []
    for group in groups.values():
        candidate = best_of(group)
        if best_overall is None:
            best_overall, best_group = candidate, group
            continue
        direction = candidate.conditions.metric_direction
        assert candidate.value is not None and best_overall.value is not None
        if _is_better(candidate.value, best_overall.value, direction or "higher"):
            best_overall, best_group = candidate, group

    assert best_overall is not None
    comparable_ids = [r.paper_id for r in best_group]
    for result in valued:
        if result.paper_id == best_overall.paper_id:
            continue
        reasons = condition_mismatches(best_overall.conditions, result.conditions)
        if reasons:
            mismatches[result.paper_id] = reasons

    if len(best_group) < 2:
        return WinnerDecision(
            None,
            None,
            "no_comparable_result_under_matched_conditions",
            comparable_ids,
            mismatches,
        )

    relations = _beats_relations(best_group)
    methods = {r.method for r in best_group}
    for (winner_method, loser_method), paper_id in relations.items():
        if (loser_method, winner_method) in relations:
            return WinnerDecision(
                None,
                None,
                f"contradictory_reports_under_matched_conditions:{paper_id}",
                comparable_ids,
                mismatches,
            )
    del methods  # (relation keys already carry the method pairs)

    if not _has_matched_baseline(best_overall, best_group):
        return WinnerDecision(
            None,
            None,
            "winner_without_matched_baseline",
            comparable_ids,
            mismatches,
        )

    return WinnerDecision(
        best_overall.paper_id,
        best_overall.method,
        "matched_conditions_with_matched_baseline",
        comparable_ids,
        mismatches,
    )
