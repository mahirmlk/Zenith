/// <reference types="vitest/globals" />
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { EvidenceComparisonTable } from '@/components/EvidenceComparisonTable';
import { EvidenceDrawer } from '@/components/EvidenceDrawer';
import * as api from '@/lib/api';
import type { InvestigationRow } from '@/lib/api';

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...actual,
    fetchClaimEvidence: vi.fn(),
    reviewClaim: vi.fn(),
  };
});

function row(overrides: Partial<InvestigationRow>): InvestigationRow {
  return {
    paper_id: 'paper-1',
    document_id: null,
    title: 'Dense Retrieval Study',
    status: 'reported',
    value: 0.72,
    unit: 'fraction',
    condition: {
      dataset: 'D',
      split: 'S',
      metric_name: 'recall_at_10',
      compute: null,
    },
    claim_id: 'claim-1',
    chunk_id: 'chunk-1',
    evidence_status: 'abstract_only',
    ...overrides,
  };
}

describe('EvidenceComparisonTable', () => {
  it('shows a winner only when the rules declared one', () => {
    render(
      <EvidenceComparisonTable
        rows={[row({})]}
        baseline="BM25"
        winnerPaperId="paper-1"
        winnerReason="matched_conditions_with_matched_baseline"
        mismatches={{}}
        onOpenEvidence={vi.fn()}
      />,
    );
    expect(screen.getByText(/Winner under matched conditions/)).toBeInTheDocument();
  });

  it('withholds a winner and explains mismatches', () => {
    render(
      <EvidenceComparisonTable
        rows={[
          row({}),
          row({ paper_id: 'paper-2', title: 'Other Study', claim_id: null, value: 0.81 }),
        ]}
        baseline="BM25"
        winnerPaperId={null}
        winnerReason="no_comparable_result_under_matched_conditions"
        mismatches={{ 'paper-2': ['mismatch:split'] }}
        onOpenEvidence={vi.fn()}
      />,
    );
    expect(screen.getByText(/No winner declared/)).toBeInTheDocument();
    expect(screen.getByText(/Not comparable: mismatch:split/)).toBeInTheDocument();
  });

  it('labels abstract-only, not-reported and extraction-failed rows separately', () => {
    render(
      <EvidenceComparisonTable
        rows={[
          row({ paper_id: 'a', title: 'Abstract One', status: 'abstract_only', value: null, claim_id: null }),
          row({ paper_id: 'b', title: 'Missing One', status: 'not_reported', value: null, claim_id: null }),
          row({ paper_id: 'c', title: 'Broken One', status: 'extraction_failed', value: null, claim_id: null }),
        ]}
        baseline={null}
        winnerPaperId={null}
        winnerReason={null}
        mismatches={{}}
        onOpenEvidence={vi.fn()}
      />,
    );
    expect(screen.getByText('abstract only')).toBeInTheDocument();
    expect(screen.getAllByText('not reported').length).toBeGreaterThan(0);
    expect(screen.getByText('extraction failed')).toBeInTheDocument();
  });

  it('opens evidence for a reported row', () => {
    const onOpenEvidence = vi.fn();
    render(
      <EvidenceComparisonTable
        rows={[row({})]}
        baseline="BM25"
        winnerPaperId={null}
        winnerReason={null}
        mismatches={{}}
        onOpenEvidence={onOpenEvidence}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'View source' }));
    expect(onOpenEvidence).toHaveBeenCalledWith('claim-1');
  });
});

describe('EvidenceDrawer', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.fetchClaimEvidence).mockResolvedValue({
      claim_id: 'claim-1',
      claim_text: 'Dense retriever reaches Recall@10 of 0.72.',
      value_numeric: 0.72,
      unit: 'fraction',
      condition: {},
      provenance: 'extractive',
      status: 'supported',
      evidence: [
        {
          id: 'ev-1',
          chunk_id: 'chunk-1',
          paper_id: 'paper-1',
          paper_title: 'Dense Retrieval Study',
          excerpt: 'The dense retriever reaches Recall@10 of 0.72 against 0.68 for BM25.',
          locator: { kind: 'abstract_sentence', start_offset: 10, end_offset: 80 },
          relation: 'supports',
          verified: true,
        },
      ],
    });
    vi.mocked(api.reviewClaim).mockResolvedValue({
      id: 'rev-1',
      claim_id: 'claim-1',
      action: 'correct',
      status_after: 'corrected',
      created_at: '2026-01-01T00:00:00Z',
    });
  });

  function renderDrawer(canWrite: boolean, onReviewed = vi.fn()) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <EvidenceDrawer claimId="claim-1" canWrite={canWrite} onClose={vi.fn()} onReviewed={onReviewed} />
      </QueryClientProvider>,
    );
    return onReviewed;
  }

  it('shows the exact excerpt with verification state', async () => {
    renderDrawer(true);
    expect(await screen.findByText(/reaches Recall@10 of 0.72 against 0.68/)).toBeInTheDocument();
    expect(screen.getByText(/excerpt verified against stored text/)).toBeInTheDocument();
  });

  it('submits a correction with value and unit', async () => {
    const onReviewed = renderDrawer(true);
    await screen.findByText(/reaches Recall@10 of 0.72 against 0.68/);
    fireEvent.change(screen.getByLabelText(/^Corrected value/), { target: { value: '0.71' } });
    fireEvent.change(screen.getByLabelText(/^Corrected unit/), { target: { value: 'fraction' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save correction' }));
    await waitFor(() => expect(api.reviewClaim).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.reviewClaim).mock.calls[0][1]).toMatchObject({
      action: 'correct',
      corrected_value: 0.71,
      corrected_unit: 'fraction',
    });
  });

  it('hides review controls from viewers', async () => {
    renderDrawer(false);
    await screen.findByText(/reaches Recall@10 of 0.72 against 0.68/);
    expect(screen.queryByRole('button', { name: 'Save correction' })).not.toBeInTheDocument();
  });
});
