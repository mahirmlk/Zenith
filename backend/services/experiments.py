"""Experiment contract: frozen plans, result import evaluation, exports.

Implements experiment-workspace §5. Plans are built from one selected claim
with exact evidence excerpts; user choices and suggested defaults are
labelled. Imported measurements are scored by the deterministic evaluator
in `services/experiment_evaluation.py` — a plan, a repository link, or a
self-reported upload never marks anything reproduced, and hosted execution
stays disabled.
"""
import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from services.experiment_evaluation import (
    SUPPORTED_CRITERIA,
    MetricSpec,
    TrialInput,
    evaluate_trials,
)

ExperimentMode = Literal["exact", "proxy"]
Verdict = Literal["adopt", "defer", "reject", "inconclusive"]


class PlanCriteria(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_absolute_gain: float
    peak_ram_gb_exclusive_max: float | None = None

    def as_dict(self) -> dict[str, Any]:
        criteria: dict[str, Any] = {"min_absolute_gain": self.min_absolute_gain}
        if self.peak_ram_gb_exclusive_max is not None:
            criteria["peak_ram_gb_exclusive_max"] = self.peak_ram_gb_exclusive_max
        return criteria


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, max_length=2000)
    source: Literal["paper_reported", "model_suggestion", "user_choice"] = "user_choice"


class ResultImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: MetricSpec
    dataset_fingerprint: str = Field(..., min_length=1, max_length=500)
    split: str = Field(..., min_length=1, max_length=200)
    hardware: str = Field(..., min_length=1, max_length=500)
    provenance: str = Field(..., min_length=1, max_length=1000)
    mode: ExperimentMode = "exact"
    deviations: list[str] = Field(default_factory=list, max_length=20)
    trials: list[TrialInput] = Field(..., min_length=1, max_length=50)


def validate_criteria(criteria: dict[str, Any]) -> dict[str, Any]:
    """Reject unknown criteria keys instead of silently ignoring them."""
    unknown = sorted(set(criteria) - SUPPORTED_CRITERIA)
    if unknown:
        raise ValueError(f"Unsupported criteria: {', '.join(unknown)}")
    if "min_absolute_gain" not in criteria:
        raise ValueError("min_absolute_gain criterion is required")
    return criteria


def import_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_plan_snapshot(
    *,
    question: dict[str, Any],
    claim: dict[str, Any],
    evidence: list[dict[str, Any]],
    plan_revision: str,
    mode: ExperimentMode,
    criteria: PlanCriteria,
    dataset_revision: str | None,
    deviations: list[str],
    steps: list[PlanStep] | None,
    extra_unknowns: list[str],
) -> dict[str, Any]:
    """Assemble the frozen §5 snapshot. Unknowns are derived, never invented."""
    raw_condition = claim.get("condition")
    condition: dict[str, Any] = raw_condition if isinstance(raw_condition, dict) else {}
    raw_metric = question.get("target_metric")
    target_metric: dict[str, Any] = raw_metric if isinstance(raw_metric, dict) else {}
    metric_name = str(condition.get("metric_name") or target_metric.get("name") or "metric")
    metric_scale = str(condition.get("metric_scale") or target_metric.get("scale") or "unknown")
    metric_direction = str(
        condition.get("metric_direction") or target_metric.get("direction") or "higher"
    )

    unknowns: list[str] = []
    for field_name, label in (
        ("split", "Published split"),
        ("dataset_version", "Published dataset version"),
        ("protocol", "Published evaluation protocol"),
        ("compute", "Published compute / resource requirements"),
    ):
        if not condition.get(field_name):
            unknowns.append(label)
    for item in extra_unknowns:
        if item and item not in unknowns:
            unknowns.append(item)
    if not dataset_revision:
        unknowns.insert(0, "Local dataset revision not yet chosen")

    default_steps: list[PlanStep] = [
        PlanStep(
            text=f"Reproduce the reported setup behind the selected claim: {claim.get('claim_text')}",
            source="paper_reported",
        ),
        PlanStep(
            text=(
                "Run the candidate and the baseline on the same local split and record "
                "candidate_value, baseline_value and peak_ram_gb for every trial."
            ),
            source="model_suggestion",
        ),
    ]
    chosen_steps = steps if steps else default_steps

    return {
        "schema_version": 1,
        "plan_revision": plan_revision,
        "question_id": str(question["id"]),
        "claim_id": str(claim["id"]),
        "claim_text": str(claim.get("claim_text") or ""),
        "claim_value": claim.get("value_numeric"),
        "claim_unit": claim.get("unit"),
        "claim_condition": condition,
        "evidence": evidence,
        "mode": mode,
        "baseline": question.get("baseline"),
        "candidate": condition.get("method"),
        "dataset_revision": dataset_revision,
        "split": condition.get("split"),
        "metric": {
            "name": metric_name,
            "scale": metric_scale,
            "direction": metric_direction,
        },
        "criteria": criteria.as_dict(),
        "steps": [step.model_dump() for step in chosen_steps],
        "deviations": deviations,
        "unknowns": unknowns,
        "provenance": {
            "paper_reported": "Selected claim and its exact evidence excerpts.",
            "model_suggestion": "Suggested local-test procedure steps.",
            "user_choice": "Criteria, deviations and any user-edited steps frozen here.",
        },
        "execution": "disabled",
        "reproduction_claimed": False,
    }


def evaluate_import(snapshot: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Validate an import against the frozen plan and score it deterministically.

    Unit/scale mismatches against the frozen metric raise ``ValueError``
    (the router maps them to 422). Missing measurements do not raise: the
    evaluator returns ``inconclusive`` per §5.
    """
    try:
        imported = ResultImport.model_validate(payload)
    except ValidationError as exc:
        raise ValueError("invalid_result_import") from exc

    plan_metric = MetricSpec.model_validate(snapshot.get("metric") or {})
    if imported.metric.name != plan_metric.name:
        raise ValueError(
            f"metric mismatch: imported {imported.metric.name}, plan froze {plan_metric.name}"
        )
    if imported.metric.scale != plan_metric.scale:
        raise ValueError(
            f"unit mismatch: imported scale {imported.metric.scale}, plan froze {plan_metric.scale}"
        )
    if imported.metric.direction != plan_metric.direction:
        raise ValueError(
            f"direction mismatch: imported {imported.metric.direction}, plan froze {plan_metric.direction}"
        )

    mode: ExperimentMode = "proxy" if (imported.mode == "proxy" or imported.deviations) else "exact"
    outcome = evaluate_trials(
        metric=plan_metric,
        criteria=dict(snapshot.get("criteria") or {}),
        trials=imported.trials,
        mode=mode,
    )
    evaluation = outcome.model_dump(mode="json")
    evaluation["dataset_fingerprint"] = imported.dataset_fingerprint
    evaluation["split"] = imported.split
    evaluation["hardware"] = imported.hardware
    evaluation["provenance"] = imported.provenance
    evaluation["deviations"] = imported.deviations
    return evaluation


def _format_value(value: Any, unit: Any) -> str:
    if value is None:
        return "not reported"
    return f"{value} {unit}".strip()


def render_plan_markdown(
    snapshot: dict[str, Any],
    *,
    evaluation: dict[str, Any] | None = None,
    decision: dict[str, Any] | None = None,
) -> str:
    """Human-readable plan export; decision report when evaluation+decision exist."""
    lines: list[str] = []
    lines.append(f"# Experiment plan {snapshot.get('plan_revision')}")
    lines.append("")
    lines.append(f"- Mode: {snapshot.get('mode')} (published setup vs local test)")
    lines.append(f"- Baseline: {snapshot.get('baseline') or 'not reported'}")
    lines.append(f"- Candidate: {snapshot.get('candidate') or 'selected claim method'}")
    metric = snapshot.get("metric") or {}
    lines.append(
        f"- Metric: {metric.get('name')} ({metric.get('scale')}, higher is "
        f"{'better' if metric.get('direction') == 'higher' else 'worse'})"
    )
    lines.append(f"- Dataset revision: {snapshot.get('dataset_revision') or 'not chosen yet'}")
    lines.append("")
    lines.append("## Selected claim (paper-reported)")
    lines.append(str(snapshot.get("claim_text") or ""))
    lines.append(
        f"- Reported value: {_format_value(snapshot.get('claim_value'), snapshot.get('claim_unit'))}"
    )
    lines.append("")
    lines.append("## Evidence")
    for item in snapshot.get("evidence") or []:
        if isinstance(item, dict):
            lines.append(f"- “{item.get('excerpt')}”")
            locator = item.get("locator") or {}
            lines.append(f"  - Locator: {json.dumps(locator, sort_keys=True)}")
    lines.append("")
    lines.append("## Frozen success rule (user choice)")
    for key, value in (snapshot.get("criteria") or {}).items():
        lines.append(f"- {key}: {value}")
    lines.append("")
    lines.append("## Steps")
    for step in snapshot.get("steps") or []:
        if isinstance(step, dict):
            lines.append(f"- [{step.get('source')}] {step.get('text')}")
    lines.append("")
    deviations = snapshot.get("deviations") or []
    lines.append("## Deviations from the published setup")
    if deviations:
        lines.extend(f"- {item}" for item in deviations)
    else:
        lines.append("- None declared")
    lines.append("")
    lines.append("## Unknowns")
    for item in snapshot.get("unknowns") or []:
        lines.append(f"- {item}")
    lines.append("")
    lines.append(
        "Provenance is kept separate: paper-reported claim above, model-suggested "
        "steps labelled, user choices frozen in the success rule. No result is "
        "marked reproduced by this plan."
    )

    if evaluation is not None:
        lines.append("")
        lines.append("## Imported local measurement (user-measured)")
        lines.append(f"- Outcome: {evaluation.get('outcome')} (mode: {evaluation.get('mode')})")
        lines.append(f"- Mean gain: {evaluation.get('mean_gain')}")
        lines.append(f"- Trials: {evaluation.get('trial_count')}")
        lines.append(f"- Dataset fingerprint: {evaluation.get('dataset_fingerprint')}")
        lines.append(f"- Split: {evaluation.get('split')} · Hardware: {evaluation.get('hardware')}")
        lines.append(f"- Provenance: {evaluation.get('provenance')}")
        for criterion in evaluation.get("criteria") or []:
            if isinstance(criterion, dict):
                lines.append(
                    f"- Criterion {criterion.get('criterion')}: {criterion.get('passed')} ({criterion.get('detail')})"
                )
        missing = evaluation.get("missing") or []
        if missing:
            lines.append(f"- Missing measurements: {', '.join(str(m) for m in missing)}")
        lines.append(
            "- Significance is never claimed from imported trials; a single "
            "trial has no dispersion estimate."
        )

    if decision is not None:
        lines.append("")
        lines.append("## Decision (user-recorded)")
        lines.append(f"- Verdict: {decision.get('verdict')}")
        lines.append(f"- Reason: {decision.get('reason')}")
        lines.append(f"- Recorded: {decision.get('created_at')}")
    lines.append("")
    return "\n".join(lines)
