# Zenith | From a paper to a tested result

**Product and architecture proposal · 10 December 2026**

Based on a static review of [mahirmlk/Zenith at 797c9e4](https://github.com/mahirmlk/Zenith/tree/797c9e4ff6cd448e7234611470c1cc6c8310bcad). The live database, deployed services and test suite were not run. This document is a follow-up to the repository’s existing [update.md](https://github.com/mahirmlk/Zenith/blob/797c9e4ff6cd448e7234611470c1cc6c8310bcad/update.md). Preserve that plan and its section references. If adopting this proposal in Git, use `docs/experiment-workspace.md`.

## 1. Product decision

Build Zenith for ML engineers deciding **which result is worth trying, what it would take, and whether it worked on their data**. Keep the feed for discovery. Make a saved research question the main unit of work. Each question should lead to a decision a teammate can inspect, revise and repeat.

The first release should do one job well. Let an engineer select two to five papers, inspect a particular benchmark result, compare the experimental conditions, and export a feasible test. Then let them import measurements and record a decision. The lasting value is the connection between published evidence, engineering constraints and the team's own results.

**Suggested homepage copy**

> Choose a result worth testing. See the exact evidence, plan a smaller experiment, and compare what you measured with what the paper reported.

### A demo worth building first

Use a small, clearly marked synthetic fixture. Ask “Should I replace BM25 with a dense retriever on a 16 GB CPU laptop?”

| What Zenith finds | What the engineer sees |
|---|---|
| Paper A reports Recall@10 of 0.72 against 0.68 on split S | Open the exact table row, column header and baseline. Show +0.04 absolute. |
| Paper B reports 0.81 on a different split with reranking | Show both results side by side. Explain why 0.81 cannot win this comparison. |
| Neither paper reports peak RAM on the user's machine | Mark memory fit unknown. Propose a small local trial and a stop condition. |
| A local run on a subset returns 0.70 against 0.69 with 9 GB peak RAM | Show +0.01 locally. Label this a proxy test. Keep the published and local deltas separate. |

For this demo, set the acceptance rule **before** importing results. Require at least +0.02 Recall@10 over the same local baseline and peak RAM below 12 GB. Recommend keeping BM25 for now because the gain misses the threshold. Let the user record a reason and revisit the decision when stronger evidence arrives. These numbers illustrate behavior only.

## 2. What the code does today

Paths below refer to the reviewed commit. Prioritize observable behavior over feature labels in the README.

| Area | Code finding | Required change |
|---|---|---|
| Discovery | `backend/agents/orchestrator.py` always goes from research to summaries to memory ranking. A graph exception can fall through to a complete result. | Rank a shortlist before expensive summaries. Separate a valid empty search, partial results and failed runs. |
| Research | `backend/routers/research.py` accepts a project ID but ranks the 50 newest global papers for answers and comparisons. It sorts retrieved IDs and emits generic relevance statements. | Use the selected project sources, preserve relevance order and answer with supported claims. |
| Retrieval | `backend/routers/retrieval.py` limits public candidates to 200 recent papers. Both routers call `hybrid_rank` without vector scores. `backend/services/retrieval.py` retains zero-score rows. | Retrieve candidates across the eligible corpus. Measure keyword and semantic retrieval separately. Abstain when evidence is weak. |
| Evidence | `backend/services/evidence_store.py` defines spans but checks paper IDs only. `backend/agents/research_types.py` leaves datasets, metrics and limitations blank. | Require a versioned passage or table cell for each factual field. Preserve unknowns. |
| Implementation | `backend/agents/implementation_planner.py` uses a summary or abstract excerpt and five fixed steps. `backend/routers/implementations.py` exports only part of the model. | Generate a test for one selected result and export the exact saved revision. |
| Workspace | `frontend/app/projects/page.tsx` creates and lists projects. The rows have no link into a workspace. `backend/routers/projects.py` has notes and members but lacks source management routes. | Connect feed, paper detail, project sources, comparison and experiment history. |
| Monitoring | `backend/services/ingestion.py` matches a title substring on new papers without consulting enabled state or cadence. | Schedule due watches and explain how each match affects a saved question. |
| Evaluation | `evals/runners/run_evals.py` constructs predictions from expected answers. `backend/tests/test_research.py` tests routing and an unverified code label. | Retain these as unit checks. Evaluate actual pipeline outputs independently. |

## 3. The user experience

- [x] **Discover.** Keep quick search fast. Add “Add to project” and multi-select “Compare” to the feed and paper detail. Distinguish bookmarking from adding a source. Persist a paper discovered by live search before linking it to a project.
- [x] **Start a question.** Open `/projects/[id]` from the list. Ask for the decision, baseline, target metric, dataset and optional constraints such as CPU, RAM, time and cost. Accept unknowns. Offer the demo without requiring provider calls.
- [x] **Inspect evidence.** Use one table with methods as rows and dataset, split, metric, baseline, result, compute, limitations and code provenance as columns. Clicking a value opens the source at its section, page or table. Show “abstract only”, “not reported” and “extraction failed” separately. Allow corrections with author, timestamp and original value.
- [x] **Choose a test.** Pin one claim. Present the published setup and the smallest useful local test side by side. Highlight substitutions and what each one prevents the user from concluding. Let the user edit and freeze the success rule.
- [x] **Record an outcome.** Accept manual entry or a validated JSON file. Show measurements, deviations, pass/fail by criterion and remaining uncertainty. Let the engineer save adopt, defer, reject or inconclusive with a reason. Export a Markdown decision report linking back to sources and a machine-readable experiment manifest.
- [x] **Return later.** Reopen the last decision, unresolved gaps and relevant changes. A new paper may trigger review. It must never rewrite an accepted decision automatically.

Use the existing Next.js components and TanStack Query. Move project requests into the typed API client in `frontend/lib/api.ts`. Keep filters in the URL. Support keyboard navigation, a stacked mobile evidence view, retry for failed sources, and persistent progress after refresh. Keep the citation graph as a way to find missing baselines or follow-up work.

## 4. Architecture and agent behavior

Keep the Python modular monolith, FastAPI, LangGraph, Supabase/Postgres, pgvector and Next.js. Run a worker from the same backend package. Reuse the model router, provider clients, existing schemas and event API. No new microservice, graph database or autonomous coding environment is needed for this release.

| Boundary | Responsibility |
|---|---|
| FastAPI routers | Validate Pydantic requests, resolve project role, submit jobs, return saved artifacts and stream progress. |
| Application services | Own project scope, source registration, retrieval, comparison rules, experiment evaluation and transactions. Keep these callable from tests without HTTP. |
| LangGraph | Choose the next evidence-gathering step, extract structured facts, identify missing information and synthesize a supported answer. |
| Worker | Claim a job, execute bounded steps, persist events and checkpoints, respect cancellation and finalize once. |
| Postgres | Own runs, immutable source revisions, facts, plans, measurements and decisions. Redis can cache or signal ready work. |

### Two execution paths

**Quick search** → fetch and deduplicate → rank by query → optionally personalize → summarize only the visible shortlist. Keep a failed provider visible and retain results from successful providers.

**Project investigation** → load the question and pinned sources → retrieve passages → extract structured facts → verify evidence → compare conditions → identify gaps → prepare a decision or request missing input.

Make the second path adaptive with a narrow loop. For a missing split, inspect the evaluation section and table notes. For a missing baseline, inspect the cited method. If a source lies outside the project, offer it for approval before adding it. If the user has supplied no objective, ask which metric matters. Stop after two additional retrieval rounds, no new evidence, cancellation or the configured call, time or cost limit, whichever comes first. Persist the reason for stopping.

Use explicit actions for compare and plan. Keep `classify_task` as a suggestion for free text. Store typed outputs and short activity messages. Use deterministic code for arithmetic, unit conversion, comparability and pass/fail. Let the model explain these decisions using validated records.

### Evidence and retrieval rules

1. Resolve eligible source IDs once for every research operation. Apply that filter before keyword and vector candidate selection. An empty project returns an empty state. Never silently switch to the public corpus.
2. Extend `backend/services/firecrawl.py` beyond a cache keyed only by paper ID. Store canonical paper ID, source revision, content hash, extraction version, URL and coverage. Parse permitted full text by section and preserve table headers, units, captions and row labels. Use section anchors when page numbers are unavailable.
3. Query a Postgres full-text index and pgvector independently, then merge by stable chunk ID using reciprocal rank fusion. Keep BM25 as an offline baseline. Log which retrieval mode actually ran. Test single-candidate, tied-score, older-paper and no-match cases.
4. Extend `EvidenceItem` and `Claim`. Each factual value needs a source revision, chunk ID, exact excerpt or table coordinates and relation. Check the excerpt against stored text. Check that the evidence supports the specific claim separately. A valid ID alone is insufficient. Flag ambiguous extractions for review and withhold unsupported numbers.
5. Compare only matching tasks, datasets, versions, splits, metric definitions, units, evaluation protocols and relevant resource conditions. Require matched baselines for improvement claims. Show the mismatch reason otherwise. Distinguish a contradiction under matched conditions from different setups.
6. Cache verified extraction by source revision, parser, model, prompt and schema version. Keep annotations and private project content scoped to their project. Recompute only affected facts when a source changes.

## 5. Experiment contract

Replace the fixed checklist in `make_plan` with a revisioned plan built from the selected claim. Include the method steps, required data and preprocessing, baseline, hyperparameters, dependencies, seeds, evaluation procedure, expected outputs and unresolved details. Link each reported setting to evidence. Mark user choices and suggested defaults explicitly. Keep repository links unverified until reviewed.

A minimal example of the proposed JSON export follows. In a real plan, the claim ID resolves to the saved evidence and the dataset revision resolves to a recorded fingerprint.

```json
{
  "schema_version": 1,
  "plan_revision": "demo-plan-v1",
  "claim_id": "demo-paper-a-table-2-row-3",
  "mode": "proxy",
  "baseline": "BM25",
  "candidate": "dense retriever",
  "dataset_revision": "demo-subset-v1",
  "split": "test",
  "metric": {"name": "recall_at_10", "scale": "fraction", "direction": "higher"},
  "criteria": {"min_absolute_gain": 0.02, "peak_ram_gb_exclusive_max": 12},
  "deviations": ["Smaller corpus", "CPU evaluation"],
  "unknowns": ["Published peak RAM"]
}
```

The import must reference a frozen plan revision and include baseline and candidate measurements, metric definition, dataset fingerprint, split, hardware, units, seed or deterministic setting and run provenance. Allow multiple trials. Preserve raw values, show dispersion and avoid claiming significance from one trial. A missing required measurement yields inconclusive. Reject invalid units and duplicate imports. If the protocol differs, preserve a separate proxy result and explain the mismatch.

Keep **paper-reported**, **model suggestion**, **user-measured** and **independently reviewed** separate. Do not mark a result reproduced based on a plan, a repository link or a self-reported upload. Keep hosted execution disabled. An export and local measurement import are sufficient for the first release.

## 6. Persistence and API changes

Check the actual schema against `docs/MIGRATIONS_RUNBOOK.md` first. The runbook describes migrations 0001–0006 as drafted at the time of writing. Verify applied versions before assigning new migration numbers. Use additive migrations, existing project IDs and foreign keys.

| Record | Required fields and invariants |
|---|---|
| Existing projects and project_sources | Add questions with objective, constraints and baseline. Deduplicate project/paper links. Preserve notes and support shared projects in the list. |
| paper_versions, evidence_chunks | Immutable version hash, extraction status, locators, text, search index and embedding version. Pin each analysis to its source versions. |
| claims, claim_evidence | Question, structured condition/value/unit, relation, provenance and review history. Permit multiple sources per claim. |
| experiment_plans, experiment_results, decisions | Immutable plan revisions, result import hash, measured values and rationale. Preserve earlier decisions after a correction. |
| Existing research_runs and run_events | Add task, request hash, input snapshot, lease, attempt, terminal reason, usage and artifact reference. Retain unique run sequence and per-user idempotency indexes. |
| watch_matches | Unique watch, paper revision and change identifier. Track processing and notification status. |

Use one role policy across project listing, source retrieval, notes, runs, exports and changes. Owners manage membership and deletion, editors manage research content, viewers read. Align database policies with application rules. Exclude archived projects from active work. Extend account export and deletion to new records and document retention.

**Proposed endpoints** use the existing `/api` prefix. Keep older clients functional while transitioning.

| Endpoint | Behavior |
|---|---|
| GET, POST `/projects/{id}/sources` and DELETE `/projects/{id}/sources/{source_id}` | List, attach or detach a source. Preserve historical citations. |
| POST `/projects/{id}/questions` and GET `/questions/{id}` | Save the question and return its current evidence, decisions and open gaps. |
| POST `/questions/{id}/runs` | Accept task, selected source IDs and constraints. Return 202 with run ID. Reuse run status, events, stream and cancellation routes. |
| GET `/claims/{id}/evidence` and POST `/claims/{id}/reviews` | Resolve exact supporting spans and record corrections. |
| POST `/questions/{id}/plans` and GET `/plans/{id}/export` | Freeze a revision and export Markdown or JSON from that revision. |
| POST `/plans/{id}/results` and POST `/questions/{id}/decisions` | Validate measurements, calculate outcome and save the human decision. |

Route existing research answer, compare and implementation endpoints through the same services. Version response shapes when needed. Generate TypeScript types from OpenAPI and test existing feed behavior before retiring adapters.

## 7. Make long investigations reliable

- [x] Move execution out of `backend/routers/stream.py`. Both its event generator and `backend/services/job_queue.py` currently attempt to start work. The worker imports the stream router. Move execution into a shared service called only by the worker. Make SSE read-only.
- [x] Replace the Redis read-then-write start flag and destructive queue pop as the basis of ownership. Claim queued Postgres rows atomically with a renewable lease, bounded worker capacity and attempt limit. Reject writes from expired attempts. Recover abandoned work from the last completed step. Make artifact writes idempotent.
- [x] In `backend/routers/search.py`, reserve shared budget and create the queued run in one transaction. The current code creates state before budget approval and uses an in-process counter. A rejected request must leave no pending job. Reusing a key with different inputs returns a conflict.
- [x] Check cancellation before each expensive call and before finalization. Write terminal state and final event together. Enforce a single terminal transition. Persist partial results with clear source failures. Test checkpoint restore after a process restart.
- [x] Replay events after the last acknowledged sequence. Encode payloads as JSON, surface client parse errors and deduplicate events on reconnect. Replace process-local stream sessions with shared short-lived sessions for multiple API replicas.
- [x] Move watch matching into a retryable scheduled job. Honor enabled state, cadence and last check. Notify once per meaningful change, such as a corrected result, missing baseline now available or a new comparable study. Show the affected decision and let the user dismiss or reopen it.

## 8. Delivery order and release gates

Use one reviewed PR per row, splitting migrations from worker changes if needed. Keep the feed usable throughout. The first four PRs deliver an evidence-backed comparison. PR 5 completes the main product loop.

| Order and suggested branch | Deliverable | Acceptance check |
|---|---|---|
| 1 · `test/research-baseline` | Separate validator unit tests from pipeline evaluations. Add the synthetic demo and unsupported-question cases. | The current generic answer fails the new quality test. Record the baseline separately from required passing CI checks. |
| 2 · `feat/project-sources` | Project detail, questions, source management and consistent project scope. | Add two papers, refresh, reopen and see exactly those sources. Empty projects stay empty. Test each role. |
| 3 · `refactor/run-lifecycle` | Durable jobs, shared budgets, cancellation and replay. | Two observers, a worker restart and a reconnect yield one final artifact. A cancelled job stays cancelled. |
| 4 · `feat/evidence-comparison` | Versioned ingestion, retrieval, evidence drawer, comparison rules and abstention. | Open a cited table cell, find an older relevant paper and explain a mismatched split. No unsupported winner. |
| 5 · `feat/experiment-decisions` | Frozen plans, Markdown and JSON export, result import and decision history. | Run the demo end to end. Verify the +0.01 gain misses the threshold and a missing RAM value yields inconclusive. |
| 6 · `feat/decision-watchlists` | Scheduled change alerts and review workflow. | A disabled watch stays quiet, duplicate ingestion creates one alert and a revised source preserves the earlier report. |

### Evaluation and rollout

1. Build a small reviewed set with at least 30 questions across answerable, unanswerable, conflicting, abstract-only, older-source and incompatible-protocol cases. Store expected passages, metric cells and decisions separately from inputs. Hold out complete papers to test generalization.
2. In CI, run the real retrieval, parsing, validation and decision code against frozen documents and recorded model outputs. Feed only inputs to the system. Score its returned artifacts against the answer key. Separately evaluate live model extraction on a fixed budget when enabled.
3. **Proposed initial gates** on the reviewed set are zero invented citations, zero false winners on incompatible pairs, all required abstentions correct and at least 90% exact match on answerable numeric cells including unit and split. Count missing answers as misses. Report denominators, retrieval Recall@5, human-reviewed claim support, latency and cost per finished question. These are targets, not measured results.
4. Add a browser test from feed to saved decision, plus a real Postgres integration test for concurrent jobs and migration compatibility. Keep existing lint, test, type and build checks. Update README, ARCHITECTURE, STATUS, migration notes, API examples and environment documentation to match verified behavior.
5. Roll out behind project-level flags. Validate in staging, backfill selected sources in small batches and compare retrieval with the old path. If quality or cost regresses, pause new investigations, drain jobs and keep saved reports readable. Preserve all user data.

**Product success measure** — Track how many projects with a saved question reach a decision backed by a source and a measured result. Also record time to first useful comparison and why users abandon a plan. In early user tests, ask engineers to explain why a result was rejected and locate the evidence without help.

Defer additional agent personas, unrestricted repository execution, GPU provisioning, a new graph database and a broad UI rewrite. Revisit them only when a measured bottleneck or repeated user need justifies the work.

---

## Adoption record (2026-12-10)

This proposal is adopted as the active plan on branch `codex/shipment-readiness` and later. The prior programme plan formerly named `update.md` was deleted at adoption; its final revision remains recoverable from git history (commit `c60da06` and ancestors) for the many `update.md §…` references retained in code comments and docs.

This proposal was written against commit `797c9e4` (`main`). Reconciliation against the shipment-readiness branch found several §2 findings already fixed there and **not** re-implemented: project detail pages are linked from the project list (`frontend/app/projects/page.tsx`), project research already resolves attached `project_sources` instead of the global corpus (`backend/routers/research.py::_papers_for_request`), watchlists already honour `enabled` and cadence (`backend/services/ingestion.py::_notify_watchlists`), graph exceptions no longer fall through to a complete result (`backend/agents/orchestrator.py::run_orchestrator`), SSE streaming is already replay-only with cursor-based replay and Authorization-header auth (`backend/routers/stream.py`), and durable Postgres run rows/checkpoints already exist (migrations 0008/0019). Remaining §2/§4/§7 gaps are tracked by the delivery branches in §8 (`test/research-baseline`, `feat/project-sources`, `refactor/run-lifecycle`, `feat/evidence-comparison`, `feat/experiment-decisions`, `feat/decision-watchlists`), merged back to the integration branch and retained after merge. Migration numbers continue from the current head (0035 onward); the 0001–0006 runbook note in §6 is superseded by `docs/MIGRATIONS_RUNBOOK.md`.

One deliberate deviation: §4 rule 2 asks to extend `backend/services/firecrawl.py` for permitted full text. Hosted crawling stays fail-closed (see `docs/STATUS.md` release blocker 9) because redirect/egress cannot be constrained; permitted full text is ingested instead from project-uploaded PDFs, abstracts, and licence-gated public arXiv sources into versioned chunks.

## Delivery tracker

Branches are cut from `codex/shipment-readiness`, merged back with merge commits, and retained locally and on the remote after merge.

- [x] Phase 0 · `docs/adopt-experiment-workspace` — `update.md` deleted, this file adopted, pushed and merged (`25cb3aa`, merge `8340d1d`)
- [x] Phase 1 · `test/research-baseline` — pipeline eval harness, synthetic demo, deterministic comparison/evaluation services, recorded baseline (`evals/reports/pipeline_baseline_v1.json`; gate pending value-cell fix in Phase 4)
- [x] Phase 2 · `feat/project-sources` — questions API (migration 0035), feed/paper “Add to project”, multi-select compare tray, persist-before-link attach, unified role policy (`current_role` on project list)
- [x] Phase 3 · `refactor/run-lifecycle` — execution moved to `services/run_execution.py`, atomic Postgres claim/lease/attempts (migration 0036), budget+run in one transaction, single-transition finalize with terminal event, worker recovery sweep; verified on real Postgres 16 (full 0001–0036 chain + RPC checks + rollback/re-apply)
- [x] Phase 4 · `feat/evidence-comparison` — `paper_versions`/`evidence_chunks`/`claims` (migration 0037), FTS+pgvector search RPCs with BM25 RRF retrieval, excerpt-verified extraction, comparison rules in the investigation loop, evidence drawer, corrections with preserved originals; pipeline eval gate passes; 0037 verified on real Postgres
- [x] Phase 5 · `feat/experiment-decisions` — frozen plans, Markdown/JSON export of the exact revision, validated result import with deterministic pass/fail/inconclusive scoring, append-only decision history, synthetic demo loop (migration 0038; verified on real Postgres)
- [x] Phase 6 · `feat/decision-watchlists` — `watch_matches` (migration 0039), scheduled idempotent match creation linked to the affected open question, dismiss/reopen review workflow; decisions are never rewritten by new evidence (verified on real Postgres)
- [ ] Phase 7 · `maintenance/experiment-docs` — STATUS/PLAN/README/API/runbook alignment and full verification (backend/frontend/evals/Docker, staging gates reported honestly, never faked)
