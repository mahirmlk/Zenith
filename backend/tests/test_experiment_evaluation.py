"""Deterministic experiment evaluation (experiment-workspace §5)."""
import pytest

from services.experiment_evaluation import MetricSpec, TrialInput, evaluate_trials

METRIC = MetricSpec(name="recall_at_10", scale="fraction", direction="higher")
CRITERIA = {"min_absolute_gain": 0.02, "peak_ram_gb_exclusive_max": 12}


def test_demo_gain_below_threshold_fails() -> None:
    outcome = evaluate_trials(
        metric=METRIC,
        criteria=CRITERIA,
        trials=[TrialInput(candidate_value=0.70, baseline_value=0.69, peak_ram_gb=9)],
    )
    assert outcome.outcome == "fail"
    assert outcome.mean_gain == pytest.approx(0.01)
    assert outcome.significance_claimed is False
    gain_criterion = next(c for c in outcome.criteria if c.criterion == "min_absolute_gain")
    ram_criterion = next(c for c in outcome.criteria if c.criterion == "peak_ram_gb_exclusive_max")
    assert gain_criterion.passed is False
    assert ram_criterion.passed is True


def test_missing_peak_ram_is_inconclusive() -> None:
    outcome = evaluate_trials(
        metric=METRIC,
        criteria=CRITERIA,
        trials=[TrialInput(candidate_value=0.74, baseline_value=0.69, peak_ram_gb=None)],
    )
    assert outcome.outcome == "inconclusive"
    assert "peak_ram_gb_unreported" in outcome.missing


def test_all_criteria_met_passes_with_dispersion() -> None:
    outcome = evaluate_trials(
        metric=METRIC,
        criteria=CRITERIA,
        trials=[
            TrialInput(candidate_value=0.73, baseline_value=0.69, peak_ram_gb=8),
            TrialInput(candidate_value=0.75, baseline_value=0.69, peak_ram_gb=10),
        ],
    )
    assert outcome.outcome == "pass"
    assert outcome.mean_gain == pytest.approx(0.05)
    assert outcome.std_gain is not None and outcome.std_gain > 0
    assert outcome.min_gain == pytest.approx(0.04)
    assert outcome.max_gain == pytest.approx(0.06)


def test_missing_candidate_value_is_inconclusive() -> None:
    outcome = evaluate_trials(
        metric=METRIC,
        criteria={"min_absolute_gain": 0.02},
        trials=[TrialInput(candidate_value=None, baseline_value=0.69)],
    )
    assert outcome.outcome == "inconclusive"
    assert "trial_0:candidate_value" in outcome.missing


def test_no_trials_is_inconclusive() -> None:
    outcome = evaluate_trials(metric=METRIC, criteria=CRITERIA, trials=[])
    assert outcome.outcome == "inconclusive"
    assert "no_trials" in outcome.missing


def test_lower_direction_gain_is_inverted() -> None:
    metric = MetricSpec(name="median_latency", scale="ms", direction="lower")
    outcome = evaluate_trials(
        metric=metric,
        criteria={"min_absolute_gain": 100},
        trials=[TrialInput(candidate_value=240, baseline_value=390)],
    )
    assert outcome.mean_gain == pytest.approx(150)
    assert outcome.outcome == "pass"


def test_unknown_criterion_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported criteria"):
        evaluate_trials(
            metric=METRIC,
            criteria={"min_gain_typo": 0.02},
            trials=[TrialInput(candidate_value=0.7, baseline_value=0.69)],
        )


def test_peak_ram_at_limit_fails_exclusive_bound() -> None:
    outcome = evaluate_trials(
        metric=METRIC,
        criteria={"peak_ram_gb_exclusive_max": 12},
        trials=[TrialInput(candidate_value=0.74, baseline_value=0.69, peak_ram_gb=12)],
    )
    assert outcome.outcome == "fail"


def test_proxy_mode_is_labelled() -> None:
    outcome = evaluate_trials(
        metric=METRIC,
        criteria={"min_absolute_gain": 0.01},
        trials=[TrialInput(candidate_value=0.70, baseline_value=0.69)],
        mode="proxy",
    )
    assert outcome.mode == "proxy"
    assert "proxy_protocol_differs_from_paper" in outcome.notes


def test_no_criteria_is_inconclusive() -> None:
    outcome = evaluate_trials(
        metric=METRIC,
        criteria={},
        trials=[TrialInput(candidate_value=0.7, baseline_value=0.69)],
    )
    assert outcome.outcome == "inconclusive"
    assert "no_criteria" in outcome.missing
