/// <reference types="vitest/globals" />
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ExperimentPanel } from '@/components/ExperimentPanel';
import * as api from '@/lib/api';

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...actual,
    fetchPlans: vi.fn(),
    createPlan: vi.fn(),
    importPlanResult: vi.fn(),
    createDecision: vi.fn(),
    downloadPlanExport: vi.fn(),
  };
});

const valuedClaim = {
  id: 'claim-1',
  claim_text: 'Dense retriever reaches Recall@10 of 0.72 against 0.68 for BM25.',
  value_numeric: 0.72,
  unit: 'fraction',
  condition: {},
  provenance: 'extractive',
  status: 'supported',
  paper_id: 'synth-dense-a',
  chunk_id: 'chunk-1',
  created_at: '2026-01-01T00:00:00Z',
};

const frozenPlan = {
  id: 'plan-1',
  question_id: 'q-1',
  claim_id: 'claim-1',
  revision_no: 1,
  plan_revision: 'plan-v1',
  frozen_snapshot: {
    metric: { name: 'recall_at_10', scale: 'fraction', direction: 'higher' },
  },
  mode: 'exact' as const,
  criteria: { min_absolute_gain: 0.02 },
  created_at: '2026-01-01T00:00:00Z',
};

function renderPanel(canWrite: boolean) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ExperimentPanel
        questionId="q-1"
        canWrite={canWrite}
        claims={[valuedClaim]}
        decisions={[]}
        baseline="BM25"
      />
    </QueryClientProvider>,
  );
}

describe('ExperimentPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.fetchPlans).mockResolvedValue([]);
  });

  it('freezes a plan from the selected claim with frozen criteria', async () => {
    vi.mocked(api.createPlan).mockResolvedValue(frozenPlan);
    vi.mocked(api.fetchPlans).mockResolvedValue([frozenPlan]);
    renderPanel(true);
    await screen.findByRole('button', { name: 'Freeze plan' });
    fireEvent.change(screen.getByLabelText(/^Peak RAM must stay below/), { target: { value: '12' } });
    fireEvent.click(screen.getByRole('button', { name: 'Freeze plan' }));
    await waitFor(() => expect(api.createPlan).toHaveBeenCalledTimes(1));
    const payload = vi.mocked(api.createPlan).mock.calls[0][1];
    expect(payload.claim_id).toBe('claim-1');
    expect(payload.criteria.min_absolute_gain).toBe(0.02);
    expect(payload.criteria.peak_ram_gb_exclusive_max).toBe(12);
  });

  it('scores a manual import and shows the failing criterion', async () => {
    vi.mocked(api.fetchPlans).mockResolvedValue([frozenPlan]);
    vi.mocked(api.importPlanResult).mockResolvedValue({
      id: 'result-1',
      plan_id: 'plan-1',
      import_hash: 'hash-1',
      mode: 'exact',
      evaluation: {
        outcome: 'fail',
        mode: 'exact',
        mean_gain: 0.01,
        gains: [0.01],
        std_gain: null,
        trial_count: 1,
        criteria: [
          { criterion: 'min_absolute_gain', passed: false, detail: 'mean_gain=0.01 threshold=0.02' },
        ],
        missing: [],
        notes: ['single_trial_no_dispersion'],
      },
      created_at: '2026-01-01T00:00:00Z',
    });
    renderPanel(true);
    await screen.findByText(/plan-v1/);
    fireEvent.change(screen.getByLabelText(/^Candidate value/), { target: { value: '0.70' } });
    fireEvent.change(screen.getByLabelText(/^Baseline value/), { target: { value: '0.69' } });
    fireEvent.change(screen.getByLabelText(/^Peak RAM \(GB\)/), { target: { value: '9' } });
    fireEvent.change(screen.getByLabelText(/^Dataset fingerprint/), { target: { value: 'demo-subset-v1' } });
    fireEvent.change(screen.getByLabelText(/^Split$/), { target: { value: 'S' } });
    fireEvent.change(screen.getByLabelText(/^Hardware/), { target: { value: '16 GB laptop' } });
    fireEvent.click(screen.getByRole('button', { name: 'Import measurement' }));
    expect(await screen.findByText(/Outcome: fail/)).toBeInTheDocument();
    expect(screen.getByText(/mean_gain=0.01/)).toBeInTheDocument();
  });

  it('saves a human decision with its reason', async () => {
    vi.mocked(api.fetchPlans).mockResolvedValue([frozenPlan]);
    vi.mocked(api.createDecision).mockResolvedValue({
      id: 'dec-1',
      question_id: 'q-1',
      plan_id: 'plan-1',
      result_id: null,
      verdict: 'reject',
      reason: 'Gain misses the frozen threshold.',
      author_id: 'u1',
      created_at: '2026-01-01T00:00:00Z',
    });
    renderPanel(true);
    await screen.findByText(/plan-v1/);
    fireEvent.change(screen.getByLabelText(/^Verdict/), { target: { value: 'reject' } });
    fireEvent.change(screen.getByLabelText(/^Reason/), { target: { value: 'Gain misses the frozen threshold.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save decision' }));
    await waitFor(() => expect(api.createDecision).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.createDecision).mock.calls[0][1]).toMatchObject({
      verdict: 'reject',
      reason: 'Gain misses the frozen threshold.',
      plan_id: 'plan-1',
    });
  });

  it('hides write controls from viewers', async () => {
    renderPanel(false);
    await waitFor(() => expect(api.fetchPlans).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: 'Freeze plan' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save decision' })).not.toBeInTheDocument();
  });
});
