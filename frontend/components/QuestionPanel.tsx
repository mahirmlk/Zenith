'use client';

import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createQuestion,
  fetchQuestion,
  fetchRunStatus,
  listQuestions,
  loadDemo,
  runQuestionInvestigation,
  type ResearchQuestion,
} from '@/lib/api';
import { EvidenceComparisonTable } from '@/components/EvidenceComparisonTable';
import { EvidenceDrawer } from '@/components/EvidenceDrawer';
import { ExperimentPanel } from '@/components/ExperimentPanel';

interface QuestionPanelProps {
  projectId: string;
  canWrite: boolean;
}

const inputClass =
  'w-full rounded-xl border border-zenith-border bg-white px-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-1 focus:ring-zenith-secondary';
const labelClass = 'block text-xs font-semibold uppercase tracking-wide text-zenith-muted';

/**
 * Saved research questions for a project (experiment-workspace §3). Unknowns
 * stay empty. Detail panels show source counts and recorded gaps; evidence
 * and decision collections are populated by later phases and render only
 * when present.
 */
export function QuestionPanel({ projectId, canWrite }: QuestionPanelProps) {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [drawerClaimId, setDrawerClaimId] = useState<string | null>(null);
  const [decision, setDecision] = useState('');
  const [baseline, setBaseline] = useState('');
  const [metricName, setMetricName] = useState('');
  const [metricScale, setMetricScale] = useState('fraction');
  const [metricDirection, setMetricDirection] = useState<'higher' | 'lower'>('higher');
  const [dataset, setDataset] = useState('');
  const [cpu, setCpu] = useState('');
  const [peakRam, setPeakRam] = useState('');
  const [timeBudget, setTimeBudget] = useState('');
  const [costBudget, setCostBudget] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const questionsQuery = useQuery({
    queryKey: ['questions', projectId],
    queryFn: () => listQuestions(projectId),
  });
  const detailQuery = useQuery({
    queryKey: ['question', selectedId],
    queryFn: () => fetchQuestion(selectedId as string),
    enabled: Boolean(selectedId),
  });

  const latestRun = detailQuery.data?.latest_investigation_run ?? null;
  const pollingRunId =
    activeRunId ??
    (latestRun && (latestRun.status === 'pending' || latestRun.status === 'running')
      ? latestRun.run_id
      : null);

  const runMutation = useMutation({
    mutationFn: async () => {
      if (!selectedId) throw new Error('No question selected');
      return runQuestionInvestigation(selectedId);
    },
    onSuccess: (started) => {
      setActiveRunId(started.run_id);
      void queryClient.invalidateQueries({ queryKey: ['question', selectedId] });
    },
  });

  const demoMutation = useMutation({
    mutationFn: async () => loadDemo(projectId),
    onSuccess: (seeded) => {
      setSelectedId(seeded.question_id);
      void queryClient.invalidateQueries({ queryKey: ['questions', projectId] });
      void queryClient.invalidateQueries({ queryKey: ['question', seeded.question_id] });
    },
  });

  useEffect(() => {
    if (!pollingRunId) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const status = await fetchRunStatus(pollingRunId);
        if (cancelled) return;
        if (['complete', 'failed', 'cancelled'].includes(status.status)) {
          window.clearInterval(timer);
          setActiveRunId(null);
          void queryClient.invalidateQueries({ queryKey: ['question', selectedId] });
          void queryClient.invalidateQueries({ queryKey: ['questions', projectId] });
        }
      } catch {
        // Keep polling; transient failures surface on the next tick.
      }
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [pollingRunId, selectedId, projectId, queryClient]);

  const createMutation = useMutation({
    mutationFn: async () => {
      const constraints: ResearchQuestion['constraints'] = {};
      if (cpu.trim()) constraints.cpu = cpu.trim();
      if (peakRam.trim()) {
        const parsed = Number(peakRam);
        constraints.peak_ram_gb_max = Number.isFinite(parsed) ? parsed : peakRam.trim();
      }
      if (timeBudget.trim()) constraints.time_budget = timeBudget.trim();
      if (costBudget.trim()) constraints.cost_budget = costBudget.trim();
      return createQuestion(projectId, {
        decision_text: decision.trim(),
        baseline: baseline.trim() || null,
        target_metric: metricName.trim()
          ? { name: metricName.trim(), scale: metricScale.trim() || 'fraction', direction: metricDirection }
          : null,
        dataset: dataset.trim() || null,
        constraints,
      });
    },
    onSuccess: (created) => {
      setDecision('');
      setBaseline('');
      setMetricName('');
      setDataset('');
      setCpu('');
      setPeakRam('');
      setTimeBudget('');
      setCostBudget('');
      setFormError(null);
      setSelectedId(created.id);
      void queryClient.invalidateQueries({ queryKey: ['questions', projectId] });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : 'Could not save the question.');
    },
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!decision.trim()) {
      setFormError('Describe the decision this question should answer.');
      return;
    }
    createMutation.mutate();
  };

  const questions = Array.isArray(questionsQuery.data) ? questionsQuery.data : [];

  return (
    <section className="surface-card p-5 sm:p-6" aria-labelledby="questions-heading">
      <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-zenith-secondary">
        Research question
      </p>
      <h3 id="questions-heading" className="mt-1 text-lg font-semibold text-ink-900">
        Decide with evidence
      </h3>
      <p className="mt-1 text-sm text-zenith-muted">
        Save the decision, baseline, target metric and constraints up front. Unknowns stay
        unknown until evidence is gathered.
      </p>

      {canWrite && (
        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <div>
            <label htmlFor="question-decision" className={labelClass}>
              Decision to make
            </label>
            <textarea
              id="question-decision"
              value={decision}
              onChange={(e) => setDecision(e.target.value)}
              rows={2}
              placeholder="e.g. Should BM25 be replaced by a dense retriever on a 16 GB CPU laptop?"
              className={inputClass}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="question-baseline" className={labelClass}>
                Baseline (optional)
              </label>
              <input
                id="question-baseline"
                value={baseline}
                onChange={(e) => setBaseline(e.target.value)}
                placeholder="e.g. BM25"
                className={inputClass}
              />
            </div>
            <div>
              <label htmlFor="question-dataset" className={labelClass}>
                Dataset (optional)
              </label>
              <input
                id="question-dataset"
                value={dataset}
                onChange={(e) => setDataset(e.target.value)}
                placeholder="e.g. D v2, split S"
                className={inputClass}
              />
            </div>
            <div>
              <label htmlFor="question-metric-name" className={labelClass}>
                Target metric (optional)
              </label>
              <input
                id="question-metric-name"
                value={metricName}
                onChange={(e) => setMetricName(e.target.value)}
                placeholder="e.g. recall_at_10"
                className={inputClass}
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="question-metric-scale" className={labelClass}>
                  Scale
                </label>
                <input
                  id="question-metric-scale"
                  value={metricScale}
                  onChange={(e) => setMetricScale(e.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="question-metric-direction" className={labelClass}>
                  Higher is…
                </label>
                <select
                  id="question-metric-direction"
                  value={metricDirection}
                  onChange={(e) => setMetricDirection(e.target.value as 'higher' | 'lower')}
                  className={inputClass}
                >
                  <option value="higher">Better</option>
                  <option value="lower">Worse</option>
                </select>
              </div>
            </div>
            <div>
              <label htmlFor="question-cpu" className={labelClass}>
                CPU constraint
              </label>
              <input id="question-cpu" value={cpu} onChange={(e) => setCpu(e.target.value)} placeholder="Optional" className={inputClass} />
            </div>
            <div>
              <label htmlFor="question-ram" className={labelClass}>
                Peak RAM max (GB)
              </label>
              <input id="question-ram" value={peakRam} onChange={(e) => setPeakRam(e.target.value)} placeholder="Optional" className={inputClass} />
            </div>
            <div>
              <label htmlFor="question-time" className={labelClass}>
                Time budget
              </label>
              <input id="question-time" value={timeBudget} onChange={(e) => setTimeBudget(e.target.value)} placeholder="Optional" className={inputClass} />
            </div>
            <div>
              <label htmlFor="question-cost" className={labelClass}>
                Cost budget
              </label>
              <input id="question-cost" value={costBudget} onChange={(e) => setCostBudget(e.target.value)} placeholder="Optional" className={inputClass} />
            </div>
          </div>
          {formError && (
            <p role="alert" className="text-sm font-medium text-red-700">
              {formError}
            </p>
          )}
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="rounded-xl bg-ink-900 px-5 py-2.5 text-sm font-semibold text-white shadow-button transition hover:bg-ink-800 disabled:opacity-50"
          >
            {createMutation.isPending ? 'Saving…' : 'Save question'}
          </button>
        </form>
      )}

      <div className="mt-6 space-y-2">
        {questionsQuery.isLoading ? (
          <p className="text-sm text-zenith-muted">Loading questions…</p>
        ) : questions.length === 0 ? (
          <p className="text-sm text-zenith-muted">
            No questions saved yet. Attach papers as sources, then save the decision they
            should inform.
          </p>
        ) : (
          questions.map((question) => (
            <button
              key={question.id}
              type="button"
              onClick={() => setSelectedId(question.id)}
              aria-pressed={selectedId === question.id}
              className="block w-full rounded-xl border border-zenith-border px-4 py-3 text-left hover:border-zenith-secondary/50"
            >
              <span className="block text-sm font-semibold text-ink-900">{question.decision_text}</span>
              <span className="mt-1 block text-[12px] text-zenith-muted">
                {question.status}
                {question.baseline ? ` · baseline ${question.baseline}` : ''}
                {question.target_metric ? ` · ${question.target_metric.name}` : ''}
                {question.dataset ? ` · ${question.dataset}` : ''}
              </span>
            </button>
          ))
        )}
      </div>

      {selectedId && detailQuery.data && (
        <div className="mt-4 rounded-xl border border-zenith-border bg-zenith-surface p-4" aria-live="polite">
          <p className="text-sm font-semibold text-ink-900">{detailQuery.data.question.decision_text}</p>
          <dl className="mt-2 grid gap-1 text-[13px] sm:grid-cols-2">
            <div>
              <dt className="text-zenith-muted">Project sources</dt>
              <dd className="font-semibold text-ink-900">{detailQuery.data.project_source_count}</dd>
            </div>
            <div>
              <dt className="text-zenith-muted">Evidence records</dt>
              <dd className="font-semibold text-ink-900">{detailQuery.data.claims.length}</dd>
            </div>
            <div>
              <dt className="text-zenith-muted">Decisions</dt>
              <dd className="font-semibold text-ink-900">{detailQuery.data.decisions.length}</dd>
            </div>
            <div>
              <dt className="text-zenith-muted">Open gaps</dt>
              <dd className="font-semibold text-ink-900">
                {detailQuery.data.open_gaps.length > 0
                  ? detailQuery.data.open_gaps.join('; ')
                  : 'None recorded yet'}
              </dd>
            </div>
          </dl>

          {canWrite && (
            <button
              type="button"
              onClick={() => runMutation.mutate()}
              disabled={runMutation.isPending || Boolean(pollingRunId)}
              className="mt-3 rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white shadow-button transition hover:bg-ink-800 disabled:opacity-50"
            >
              {pollingRunId ? 'Investigating…' : 'Run investigation'}
            </button>
          )}
          {canWrite && !latestRun && detailQuery.data.claims.length === 0 && (
            <button
              type="button"
              onClick={() => demoMutation.mutate()}
              disabled={demoMutation.isPending}
              className="ml-2 mt-3 rounded-xl border border-zenith-border px-4 py-2 text-sm font-semibold text-ink-900 hover:bg-zenith-surface disabled:opacity-50"
            >
              {demoMutation.isPending ? 'Loading demo…' : 'Load synthetic demo'}
            </button>
          )}
          {latestRun && (
            <p className="mt-2 text-[12px] text-zenith-muted" role="status">
              Last run: {latestRun.status}
              {latestRun.stop_reason ? ` · stopped: ${latestRun.stop_reason}` : ''}
              {latestRun.result ? ` · retrieval: ${latestRun.result.retrieval_modes.join('+')}` : ''}
            </p>
          )}
          {runMutation.isError && (
            <p role="alert" className="mt-2 text-sm font-medium text-red-700">
              Could not start the investigation. Please try again.
            </p>
          )}

          <EvidenceComparisonTable
            rows={latestRun?.result?.rows ?? []}
            baseline={detailQuery.data.question.baseline}
            winnerPaperId={latestRun?.result?.winner?.winner_paper_id ?? null}
            winnerReason={latestRun?.result?.winner?.reason ?? null}
            mismatches={latestRun?.result?.winner?.mismatches ?? {}}
            onOpenEvidence={setDrawerClaimId}
          />

          <ExperimentPanel
            questionId={selectedId}
            canWrite={canWrite}
            claims={detailQuery.data.claims}
            decisions={detailQuery.data.decisions}
            baseline={detailQuery.data.question.baseline}
          />

          <EvidenceDrawer
            claimId={drawerClaimId}
            canWrite={canWrite}
            onClose={() => setDrawerClaimId(null)}
            onReviewed={() => {
              void queryClient.invalidateQueries({ queryKey: ['question', selectedId] });
            }}
          />
        </div>
      )}
      {selectedId && detailQuery.isLoading && (
        <p className="mt-4 text-sm text-zenith-muted">Loading question…</p>
      )}
    </section>
  );
}
