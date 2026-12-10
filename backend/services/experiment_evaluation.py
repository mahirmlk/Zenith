"""Deterministic evaluation of imported experiment measurements.

Implements the experiment-workspace §5 contract: gains are computed per
trial with the metric direction taken into account, dispersion is reported,
and no statistical significance is claimed from any number of trials. A
missing required measurement yields ``inconclusive`` rather than pass/fail.
Arithmetic lives here, never in a model.
"""
import statistics
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MetricDirection = Literal["higher", "lower"]
ExperimentOutcome = Literal["pass", "fail", "inconclusive"]
ExperimentMode = Literal["exact", "proxy"]

_MIN_GAIN_CRITERION = "min_absolute_gain"
_PEAK_RAM_CRITERION = "peak_ram_gb_exclusive_max"
SUPPORTED_CRITERIA = frozenset({_MIN_GAIN_CRITERION, _PEAK_RAM_CRITERION})


class MetricSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=128)
    scale: str = Field(min_length=1, max_length=64)
    direction: MetricDirection = "higher"


class TrialInput(BaseModel):
    """One measured trial. Raw values are preserved exactly as imported."""

    model_config = ConfigDict(extra="forbid")

    candidate_value: float | None = None
    baseline_value: float | None = None
    peak_ram_gb: float | None = None
    seed: str | None = Field(default=None, max_length=128)


class CriterionResult(BaseModel):
    criterion: str
    passed: bool | None
    detail: str


class TrialEvaluation(BaseModel):
    index: int
    candidate_value: float | None
    baseline_value: float | None
    peak_ram_gb: float | None
    gain: float | None


class EvaluationOutcome(BaseModel):
    outcome: ExperimentOutcome
    mode: ExperimentMode
    metric: MetricSpec
    trial_count: int
    trials: list[TrialEvaluation] = Field(default_factory=list)
    gains: list[float] = Field(default_factory=list)
    mean_gain: float | None = None
    min_gain: float | None = None
    max_gain: float | None = None
    std_gain: float | None = None
    criteria: list[CriterionResult] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    significance_claimed: bool = False
    notes: list[str] = Field(default_factory=list)


def _directional_gain(candidate: float, baseline: float, direction: MetricDirection) -> float:
    if direction == "lower":
        return baseline - candidate
    return candidate - baseline


def evaluate_trials(
    *,
    metric: MetricSpec,
    criteria: dict[str, Any],
    trials: list[TrialInput],
    mode: ExperimentMode = "exact",
) -> EvaluationOutcome:
    """Score imported trials against frozen criteria.

    ``criteria`` may contain ``min_absolute_gain`` and/or
    ``peak_ram_gb_exclusive_max``. Unknown criteria raise ``ValueError`` so a
    misspelled rule can never silently pass. Any criterion that cannot be
    evaluated from the supplied trials makes the outcome ``inconclusive``.
    """
    unknown = sorted(set(criteria) - SUPPORTED_CRITERIA)
    if unknown:
        raise ValueError(f"Unsupported criteria: {', '.join(unknown)}")

    missing: list[str] = []
    notes: list[str] = []
    evaluations: list[TrialEvaluation] = []
    gains: list[float] = []

    if not trials:
        missing.append("no_trials")

    for index, trial in enumerate(trials):
        if trial.candidate_value is None:
            missing.append(f"trial_{index}:candidate_value")
        if trial.baseline_value is None:
            missing.append(f"trial_{index}:baseline_value")
        gain: float | None = None
        if trial.candidate_value is not None and trial.baseline_value is not None:
            gain = _directional_gain(trial.candidate_value, trial.baseline_value, metric.direction)
            gains.append(gain)
        evaluations.append(
            TrialEvaluation(
                index=index,
                candidate_value=trial.candidate_value,
                baseline_value=trial.baseline_value,
                peak_ram_gb=trial.peak_ram_gb,
                gain=gain,
            )
        )

    mean_gain = statistics.fmean(gains) if gains else None
    std_gain: float | None = None
    if len(gains) >= 2:
        std_gain = statistics.pstdev(gains)
    elif len(gains) == 1:
        notes.append("single_trial_no_dispersion")

    criterion_results: list[CriterionResult] = []

    if _MIN_GAIN_CRITERION in criteria:
        threshold = criteria[_MIN_GAIN_CRITERION]
        if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
            raise ValueError(f"Criterion {_MIN_GAIN_CRITERION} must be a number")
        if mean_gain is None:
            criterion_results.append(
                CriterionResult(
                    criterion=_MIN_GAIN_CRITERION,
                    passed=None,
                    detail="gain_not_computable",
                )
            )
        else:
            criterion_results.append(
                CriterionResult(
                    criterion=_MIN_GAIN_CRITERION,
                    passed=mean_gain >= float(threshold),
                    detail=f"mean_gain={mean_gain:.6g} threshold={float(threshold):.6g}",
                )
            )

    if _PEAK_RAM_CRITERION in criteria:
        limit = criteria[_PEAK_RAM_CRITERION]
        if not isinstance(limit, (int, float)) or isinstance(limit, bool):
            raise ValueError(f"Criterion {_PEAK_RAM_CRITERION} must be a number")
        limit_value = float(limit)
        ram_missing = any(t.peak_ram_gb is None for t in trials) or not trials
        if ram_missing:
            if trials:
                missing.append("peak_ram_gb_unreported")
            criterion_results.append(
                CriterionResult(
                    criterion=_PEAK_RAM_CRITERION,
                    passed=None,
                    detail="peak_ram_not_reported",
                )
            )
        else:
            worst = max(t.peak_ram_gb for t in trials if t.peak_ram_gb is not None)
            criterion_results.append(
                CriterionResult(
                    criterion=_PEAK_RAM_CRITERION,
                    passed=worst < limit_value,
                    detail=f"max_peak_ram_gb={worst:.6g} exclusive_limit={limit_value:.6g}",
                )
            )

    if mode == "proxy":
        notes.append("proxy_protocol_differs_from_paper")

    if any(result.passed is None for result in criterion_results) or not criterion_results:
        if not criterion_results:
            missing.append("no_criteria")
        outcome: ExperimentOutcome = "inconclusive"
    elif all(result.passed for result in criterion_results):
        outcome = "pass"
    else:
        outcome = "fail"

    return EvaluationOutcome(
        outcome=outcome,
        mode=mode,
        metric=metric,
        trial_count=len(trials),
        trials=evaluations,
        gains=gains,
        mean_gain=mean_gain,
        min_gain=min(gains) if gains else None,
        max_gain=max(gains) if gains else None,
        std_gain=std_gain,
        criteria=criterion_results,
        missing=missing,
        significance_claimed=False,
        notes=notes,
    )
