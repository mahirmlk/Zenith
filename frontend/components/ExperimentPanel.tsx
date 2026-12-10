'use client';

import { useEffect, useMemo, useState } from 'react';
import type { ChangeEvent, FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createDecision,
  createPlan,
  downloadPlanExport,
  fetchPlans,
  importPlanResult,
  type DecisionRecord,
  type ImportedResult,
  type QuestionClaimSummary,
} from '@/lib/api';

interface ExperimentPanelProps {
  questionId: string;
  canWrite: boolean;
  claims: QuestionClaimSummary[];
  decisions: DecisionRecord[];
  baseline: string | null;
}

const inputClass =
  'w-full rounded-xl border border-zenith-border bg-white px-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-1 focus:ring-zenith-secondary';
const labelClass = 'block text-xs font-semibold uppercase tracking-wide text-zenith-muted';

/**
 * Choose a test (freeze a plan from one claim), record an outcome (manual
 * entry or validated JSON import), and save a human decision.
 * Experiment-workspace §3/§5. Hosted execution stays disabled: plans export
 * for local runs, measurements come back through import.
 */
export function ExperimentPanel({ questionId, canWrite, claims, decisions, baseline }: ExperimentPanelProps) {
  const queryClient = useQueryClient();
  const valuedClaims = useMemo(
    () => claims.filter((claim) => claim.value_numeric !== null),
    [claims],
  );
  const [claimId, setClaimId] = useState('');
  const [mode, setMode] = useState<'exact' | 'proxy'>('exact');
  const [datasetRevision, setDatasetRevision] = useState('');
  const [minGain, setMinGain] = useState('0.02');
  const [peakRam, setPeakRam] = useState('');
  const [deviationsText, setDeviationsText] = useState('');
  const [selectedPlanId, setSelectedPlanId] = useState('');
  const [planError, setPlanError] = useState<string | null>(null);

  const [candidateValue, setCandidateValue] = useState('');
  const [baselineValue, setBaselineValue] = useState('');
  const [peakRamValue, setPeakRamValue] = useState('');
  const [seed, setSeed] = useState('');
  const [fingerprint, setFingerprint] = useState('');
  const [split, setSplit] = useState('');
  const [hardware, setHardware] = useState('');
  const [importError, setImportError] = useState<string | null>(null);
  const [lastImport, setLastImport] = useState<ImportedResult | null>(null);

  const [verdict, setVerdict] = useState<DecisionRecord['verdict']>('defer');
  const [reason, setReason] = useState('');
  const [decisionError, setDecisionError] = useState<string | null>(null);

  const plansQuery = useQuery({
    queryKey: ['plans', questionId],
    queryFn: () => fetchPlans(questionId),
  });
  const plans = useMemo(() => plansQuery.data ?? [], [plansQuery.data]);
  const selectedPlan = plans.find((plan) => plan.id === selectedPlanId) ?? plans[0];

  useEffect(() => {
    if (!claimId && valuedClaims.length > 0) setClaimId(valuedClaims[0].id);
  }, [claimId, valuedClaims]);

  useEffect(() => {
    if (!selectedPlanId && plans.length > 0) setSelectedPlanId(plans[0].id);
  }, [selectedPlanId, plans]);

  const freezeMutation = useMutation({
    mutationFn: () =>
      createPlan(questionId, {
        claim_id: claimId,
        mode,
        criteria: {
          min_absolute_gain: Number(minGain),
          peak_ram_gb_exclusive_max: peakRam.trim() ? Number(peakRam) : null,
        },
        dataset_revision: datasetRevision.trim() || null,
        deviations: deviationsText
          .split('\n')
          .map((line) => line.trim())
          .filter(Boolean),
      }),
    onSuccess: (plan) => {
      setPlanError(null);
      setSelectedPlanId(plan.id);
      void queryClient.invalidateQueries({ queryKey: ['plans', questionId] });
    },
    onError: (err) => {
      setPlanError(err instanceof Error ? err.message : 'Could not freeze the plan.');
    },
  });

  const importMutation = useMutation({
    mutationFn: async (payload: Record<string, unknown>) => {
      if (!selectedPlan) throw new Error('Freeze a plan before importing results.');
      return importPlanResult(selectedPlan.id, payload);
    },
    onSuccess: (result) => {
      setImportError(null);
      setLastImport(result);
      void queryClient.invalidateQueries({ queryKey: ['plans', questionId] });
      void queryClient.invalidateQueries({ queryKey: ['question', questionId] });
    },
    onError: (err) => {
      setImportError(err instanceof Error ? err.message : 'Import rejected.');
    },
  });

  const decisionMutation = useMutation({
    mutationFn: () =>
      createDecision(questionId, {
        verdict,
        reason: reason.trim(),
        plan_id: selectedPlan?.id ?? null,
        result_id: lastImport?.id ?? null,
      }),
    onSuccess: () => {
      setDecisionError(null);
      setReason('');
      void queryClient.invalidateQueries({ queryKey: ['question', questionId] });
    },
    onError: (err) => {
      setDecisionError(err instanceof Error ? err.message : 'Could not save the decision.');
    },
  });

  const handleFreeze = (event: FormEvent) => {
    event.preventDefault();
    if (!claimId) {
      setPlanError('Run an investigation first and pin a claim with a reported value.');
      return;
    }
    if (!Number.isFinite(Number(minGain))) {
      setPlanError('Enter a numeric minimum gain.');
      return;
    }
    freezeMutation.mutate();
  };

  const handleManualImport = (event: FormEvent) => {
    event.preventDefault();
    const snapshot = (selectedPlan?.frozen_snapshot ?? {}) as { metric?: { name: string; scale: string; direction: string } };
    const numericOrNull = (raw: string): number | null => {
      const trimmed = raw.trim();
      if (!trimmed) return null;
      const parsed = Number(trimmed);
      return Number.isFinite(parsed) ? parsed : null;
    };
    importMutation.mutate({
      metric: snapshot.metric ?? { name: 'recall_at_10', scale: 'fraction', direction: 'higher' },
      dataset_fingerprint: fingerprint.trim(),
      split: split.trim(),
      hardware: hardware.trim(),
      provenance: 'Manual entry in the Zenith experiment panel',
      mode,
      deviations: deviationsText.split('\n').map((l) => l.trim()).filter(Boolean),
      trials: [
        {
          candidate_value: numericOrNull(candidateValue),
          baseline_value: numericOrNull(baselineValue),
          peak_ram_gb: numericOrNull(peakRamValue),
          seed: seed.trim() || null,
        },
      ],
    });
  };

  const handleFileImport = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    try {
      const parsed: unknown = JSON.parse(await file.text());
      if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
        setImportError('Result file must contain a single JSON object.');
        return;
      }
      importMutation.mutate(parsed as Record<string, unknown>);
    } catch {
      setImportError('Result file is not valid JSON.');
    }
  };

  const handleExport = async (format: 'json' | 'md') => {
    if (!selectedPlan) return;
    try {
      const blob = await downloadPlanExport(selectedPlan.id, format);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `zenith-plan-${selectedPlan.plan_revision}.${format}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setImportError('Export failed. Please try again.');
    }
  };

  const handleDecision = (event: FormEvent) => {
    event.preventDefault();
    if (!reason.trim()) {
      setDecisionError('Give a reason for this decision.');
      return;
    }
    decisionMutation.mutate();
  };

  if (!canWrite && plans.length === 0 && decisions.length === 0) {
    return null;
  }

  return (
    <section className="mt-4 border-t border-zenith-border pt-4" aria-labelledby="experiment-heading">
      <h4 id="experiment-heading" className="text-sm font-semibold text-ink-900">
        Test it and decide
      </h4>

      {canWrite && (
        <>
          <form onSubmit={handleFreeze} className="mt-3 space-y-3" aria-label="Freeze an experiment plan">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="plan-claim" className={labelClass}>
                  Pin one claim
                </label>
                <select
                  id="plan-claim"
                  value={claimId}
                  onChange={(e) => setClaimId(e.target.value)}
                  className={inputClass}
                >
                  <option value="">Choose a reported claim…</option>
                  {valuedClaims.map((claim) => (
                    <option key={claim.id} value={claim.id}>
                      {claim.claim_text.slice(0, 90)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="plan-mode" className={labelClass}>
                  Test mode
                </label>
                <select
                  id="plan-mode"
                  value={mode}
                  onChange={(e) => setMode(e.target.value as 'exact' | 'proxy')}
                  className={inputClass}
                >
                  <option value="exact">Exact published setup</option>
                  <option value="proxy">Proxy (smaller/local test)</option>
                </select>
              </div>
              <div>
                <label htmlFor="plan-dataset-revision" className={labelClass}>
                  Local dataset revision
                </label>
                <input id="plan-dataset-revision" value={datasetRevision} onChange={(e) => setDatasetRevision(e.target.value)} placeholder="e.g. demo-subset-v1" className={inputClass} />
              </div>
              <div>
                <label htmlFor="plan-min-gain" className={labelClass}>
                  Minimum absolute gain{baseline ? ` over ${baseline}` : ''}
                </label>
                <input id="plan-min-gain" value={minGain} onChange={(e) => setMinGain(e.target.value)} inputMode="decimal" className={inputClass} />
              </div>
              <div>
                <label htmlFor="plan-peak-ram" className={labelClass}>
                  Peak RAM must stay below (GB, optional)
                </label>
                <input id="plan-peak-ram" value={peakRam} onChange={(e) => setPeakRam(e.target.value)} inputMode="decimal" className={inputClass} />
              </div>
              <div>
                <label htmlFor="plan-deviations" className={labelClass}>
                  Deviations (one per line)
                </label>
                <textarea id="plan-deviations" value={deviationsText} onChange={(e) => setDeviationsText(e.target.value)} rows={2} placeholder="Smaller corpus" className={inputClass} />
              </div>
            </div>
            {planError && (
              <p role="alert" className="text-sm font-medium text-red-700">{planError}</p>
            )}
            <button
              type="submit"
              disabled={freezeMutation.isPending || valuedClaims.length === 0}
              className="rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white shadow-button transition hover:bg-ink-800 disabled:opacity-50"
            >
              {freezeMutation.isPending ? 'Freezing…' : 'Freeze plan'}
            </button>
            {valuedClaims.length === 0 && (
              <p className="text-[12px] text-zenith-muted">
                Run an investigation first; a plan pins one claim with a reported value.
              </p>
            )}
          </form>

          {plans.length > 0 && (
            <div className="mt-4 space-y-3">
              <div>
                <label htmlFor="plan-select" className={labelClass}>
                  Frozen plan
                </label>
                <select id="plan-select" value={selectedPlan?.id ?? ''} onChange={(e) => setSelectedPlanId(e.target.value)} className={inputClass}>
                  {plans.map((plan) => (
                    <option key={plan.id} value={plan.id}>
                      {plan.plan_revision} · revision {plan.revision_no} · {plan.mode}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => void handleExport('md')} className="rounded-xl border border-zenith-border px-4 py-2 text-sm font-semibold text-ink-900 hover:bg-zenith-surface">
                  Download Markdown report
                </button>
                <button type="button" onClick={() => void handleExport('json')} className="rounded-xl border border-zenith-border px-4 py-2 text-sm font-semibold text-ink-900 hover:bg-zenith-surface">
                  Download JSON manifest
                </button>
              </div>

              <form onSubmit={handleManualImport} className="space-y-3 rounded-xl border border-zenith-border p-3" aria-label="Record a measurement">
                <h5 className="text-sm font-semibold text-ink-900">Record a measurement</h5>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor="trial-candidate" className={labelClass}>Candidate value</label>
                    <input id="trial-candidate" value={candidateValue} onChange={(e) => setCandidateValue(e.target.value)} inputMode="decimal" className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="trial-baseline" className={labelClass}>Baseline value</label>
                    <input id="trial-baseline" value={baselineValue} onChange={(e) => setBaselineValue(e.target.value)} inputMode="decimal" className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="trial-ram" className={labelClass}>Peak RAM (GB)</label>
                    <input id="trial-ram" value={peakRamValue} onChange={(e) => setPeakRamValue(e.target.value)} inputMode="decimal" className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="trial-seed" className={labelClass}>Seed / deterministic setting</label>
                    <input id="trial-seed" value={seed} onChange={(e) => setSeed(e.target.value)} className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="trial-fingerprint" className={labelClass}>Dataset fingerprint</label>
                    <input id="trial-fingerprint" value={fingerprint} onChange={(e) => setFingerprint(e.target.value)} className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="trial-split" className={labelClass}>Split</label>
                    <input id="trial-split" value={split} onChange={(e) => setSplit(e.target.value)} className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="trial-hardware" className={labelClass}>Hardware</label>
                    <input id="trial-hardware" value={hardware} onChange={(e) => setHardware(e.target.value)} className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="trial-file" className={labelClass}>…or import result JSON</label>
                    <input id="trial-file" type="file" accept="application/json,.json" onChange={handleFileImport} className={inputClass} />
                  </div>
                </div>
                <button type="submit" disabled={importMutation.isPending} className="rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white shadow-button transition hover:bg-ink-800 disabled:opacity-50">
                  {importMutation.isPending ? 'Scoring…' : 'Import measurement'}
                </button>
              </form>

              {importError && (
                <p role="alert" className="text-sm font-medium text-red-700">{importError}</p>
              )}
              {lastImport && (
                <div className="rounded-xl border border-zenith-border bg-white p-3 text-sm" role="status">
                  <p className="font-semibold text-ink-900">
                    Outcome: {lastImport.evaluation.outcome} ({lastImport.evaluation.mode})
                    {lastImport.evaluation.mean_gain !== null ? ` · mean gain ${lastImport.evaluation.mean_gain}` : ''}
                  </p>
                  <ul className="mt-1 list-disc pl-5 text-zenith-body">
                    {lastImport.evaluation.criteria.map((criterion) => (
                      <li key={criterion.criterion}>
                        {criterion.criterion}: {criterion.passed === null ? 'not evaluable' : criterion.passed ? 'pass' : 'fail'} — {criterion.detail}
                      </li>
                    ))}
                  </ul>
                  {lastImport.evaluation.missing.length > 0 && (
                    <p className="mt-1 text-zenith-muted">Missing: {lastImport.evaluation.missing.join(', ')}</p>
                  )}
                  <p className="mt-1 text-[12px] text-zenith-muted">
                    User-measured import; significance is never claimed from these trials.
                  </p>
                </div>
              )}

              <form onSubmit={handleDecision} className="space-y-3 rounded-xl border border-zenith-border p-3" aria-label="Record a decision">
                <h5 className="text-sm font-semibold text-ink-900">Record your decision</h5>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor="decision-verdict" className={labelClass}>Verdict</label>
                    <select id="decision-verdict" value={verdict} onChange={(e) => setVerdict(e.target.value as DecisionRecord['verdict'])} className={inputClass}>
                      <option value="adopt">Adopt</option>
                      <option value="defer">Defer</option>
                      <option value="reject">Reject</option>
                      <option value="inconclusive">Inconclusive</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="decision-reason" className={labelClass}>Reason</label>
                    <input id="decision-reason" value={reason} onChange={(e) => setReason(e.target.value)} className={inputClass} />
                  </div>
                </div>
                {decisionError && (
                  <p role="alert" className="text-sm font-medium text-red-700">{decisionError}</p>
                )}
                <button type="submit" disabled={decisionMutation.isPending} className="rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white shadow-button transition hover:bg-ink-800 disabled:opacity-50">
                  {decisionMutation.isPending ? 'Saving…' : 'Save decision'}
                </button>
              </form>
            </div>
          )}
        </>
      )}

      {decisions.length > 0 && (
        <div className="mt-4">
          <h5 className="text-sm font-semibold text-ink-900">Decision history</h5>
          <ul className="mt-2 space-y-2">
            {decisions.map((decision) => (
              <li key={decision.id} className="rounded-xl border border-zenith-border px-3 py-2 text-sm">
                <span className="font-semibold text-ink-900">{decision.verdict}</span>
                {' — '}
                {decision.reason}
                <span className="block text-[12px] text-zenith-muted">
                  {new Date(decision.created_at).toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[12px] text-zenith-muted">
            New evidence can trigger a review, but it never rewrites these decisions.
          </p>
        </div>
      )}
    </section>
  );
}
