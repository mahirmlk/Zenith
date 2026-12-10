# Evals (update.md §10)

The deterministic CI gate runs versioned dataset `grounded_qa_v3` against the
production hybrid ranker and extractive claim selector. It has 18 hand-authored
cases covering relevant-source ranking, supported and unsupported questions,
exact sentence support, multiple-source findings, conflicting findings,
causality wording, numeric results, acronym/entity/benchmark disambiguation,
prompt injection, and abstention. The runner checks citation IDs against the
retrieved set and source text, allowed citations, expected ranking, required and
forbidden phrases, claim counts, and abstention. It also reports abstention
accuracy, exact support, answer coverage, Recall@5, and MRR@5, with a fabricated
citation negative control. The same runner also executes `pdf_evidence_v1` (6
cases) against the production PDF page evidence selector. It checks exact
citation order, verbatim page spans and offsets, expected abstention, and
absence of forbidden instruction-like text; all four PDF metrics must equal
1.000.

`cross_paper_synthesis_v2` contains six mocked-provider contract cases: conflict
labeling, weak-support downgrade, fabricated generation anchors, unknown verifier
evidence IDs, incomplete assessments, and unsupported verifier claims downgraded
to uncertain. These fixtures test service contracts only; they do not evaluate
live provider behavior or scientific correctness.

`research_plan_v1` adds five deterministic preview cases covering task
classification, phrase-boundary false positives, source scope, bounded
ceilings, feature-gated synthesis steps, and the non-executing contract. It
does not establish that a multi-step executor exists or that the preview bounds
constrain separate API calls.

These synthetic fixtures do not establish broad PDF/page coverage, comparison
quality, synthesis quality, deployed provider behavior, or production tenant
isolation (covered separately by backend security tests and staging checks). No
production user data is included. `grounded_qa_v2.jsonl` remains the prior
12-case dataset version.

The watchlist smoke corpus includes an explicit single-token boundary check:
`cat` must not match `catalog`. This is a matcher contract fixture, separate
from the `important` relevance label. It currently exposes a substring false
positive in `_watchlist_matches`; the watchlist evaluation is expected to fail
until the token-boundary bug is fixed. The small corpus remains a smoke check,
not a human-calibrated relevance benchmark.

Run: `python evals/runners/run_evals.py`

## Pipeline evaluation baseline (experiment-workspace §8)

`evals/datasets/experiment_questions_v1.jsonl` (34 cases: answerable,
unanswerable, conflicting, abstract-only, older-source, incompatible-protocol,
and experiment-decision) runs against the clearly synthetic frozen corpus in
`evals/fixtures/synthetic_corpus.json` plus 45 deterministically generated
newer-dated fillers. `evals/runners/run_pipeline_evals.py` feeds only inputs
(question + eligible scope) through the real retrieval, extractive-claim,
comparison-rule (`backend/services/comparison_rules.py`), and
experiment-evaluation (`backend/services/experiment_evaluation.py`) code, then
scores artifacts against the separately stored answer key. A legacy variant
(newest-50 candidate window; winner = largest value ignoring conditions) is
reported alongside the fixed path.

Baseline `evals/reports/pipeline_baseline_v1.json` (regenerated 2026-12-10
after the evidence-comparison phase): overall pass rate 1.000 on the fixed
pipeline path (chunk BM25 retrieval + candidate extraction in
`services/question_investigation.py`); corpus-wide Recall@5 1.000 vs legacy
newest-50 0.615 (older-source legacy recall 0.000); legacy declares a false
winner in 9/9 conflicting/incompatible cases vs 0 for the comparison rules;
abstentions 6/6; fabricated citations 0 on both paths; value-cell accuracy
1.000 (the legacy coverage-gated extractor scored 0.800 on the same cases).
Default mode is non-gating and exits 0; `--gate` enforces the proposed §8
gates (zero fabricated citations, zero false winners, all abstentions
correct, value-cell accuracy ≥ 0.90, experiment decisions exact) and now
passes. CI runs the baseline mode.

Run: `python evals/runners/run_pipeline_evals.py` (add `--gate` to enforce).
