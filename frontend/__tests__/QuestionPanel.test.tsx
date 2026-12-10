/// <reference types="vitest/globals" />
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { QuestionPanel } from '@/components/QuestionPanel';
import { PaperCard } from '@/components/PaperCard';
import * as api from '@/lib/api';
import type { Paper } from '@/types';

const mockPaper: Paper = {
  id: 'arxiv:2401.1',
  title: 'Dense Retrieval Study',
  abstract: 'A study.',
  authors: ['Ada'],
  url: 'https://arxiv.org/abs/2401.1',
  publishedAt: '2024-01-01T00:00:00Z',
};

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...actual,
    listQuestions: vi.fn(),
    createQuestion: vi.fn(),
    fetchQuestion: vi.fn(),
  };
});

function renderPanel(canWrite: boolean) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <QuestionPanel projectId="project-1" canWrite={canWrite} />
    </QueryClientProvider>,
  );
}

describe('QuestionPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listQuestions).mockResolvedValue([]);
    vi.mocked(api.fetchQuestion).mockResolvedValue({
      question: {
        id: 'q1',
        project_id: 'project-1',
        created_by: 'u1',
        decision_text: 'Should BM25 be replaced?',
        baseline: 'BM25',
        target_metric: null,
        dataset: null,
        constraints: {},
        status: 'open',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
      project_source_count: 2,
      claims: [],
      latest_investigation_run: null,
      evidence: [],
      decisions: [],
      open_gaps: [],
    });
  });

  it('shows an honest empty state', async () => {
    renderPanel(true);
    expect(await screen.findByText(/No questions saved yet/)).toBeInTheDocument();
  });

  it('hides the create form from viewers', async () => {
    renderPanel(false);
    await screen.findByText(/No questions saved yet/);
    expect(screen.queryByLabelText(/^Decision to make/)).not.toBeInTheDocument();
  });

  it('submits decision, baseline, metric and constraints as typed payload', async () => {
    vi.mocked(api.createQuestion).mockResolvedValue({
      id: 'q-new',
      project_id: 'project-1',
      created_by: 'u1',
      decision_text: 'Should BM25 be replaced by dense retrieval?',
      baseline: 'BM25',
      target_metric: { name: 'recall_at_10', scale: 'fraction', direction: 'higher' },
      dataset: 'D v2 split S',
      constraints: { cpu: '16 GB laptop', peak_ram_gb_max: 12 },
      status: 'open',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    });
    renderPanel(true);
    fireEvent.change(screen.getByLabelText(/^Decision to make/), {
      target: { value: 'Should BM25 be replaced by dense retrieval?' },
    });
    fireEvent.change(screen.getByLabelText(/^Baseline/), { target: { value: 'BM25' } });
    fireEvent.change(screen.getByLabelText(/^Target metric/), { target: { value: 'recall_at_10' } });
    fireEvent.change(screen.getByLabelText(/^Dataset/), { target: { value: 'D v2 split S' } });
    fireEvent.change(screen.getByLabelText(/^CPU constraint/), { target: { value: '16 GB laptop' } });
    fireEvent.change(screen.getByLabelText(/^Peak RAM/), { target: { value: '12' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save question' }));
    await waitFor(() => expect(api.createQuestion).toHaveBeenCalledTimes(1));
    const payload = vi.mocked(api.createQuestion).mock.calls[0][1];
    expect(payload.decision_text).toContain('dense retrieval');
    expect(payload.baseline).toBe('BM25');
    expect(payload.target_metric).toEqual({
      name: 'recall_at_10',
      scale: 'fraction',
      direction: 'higher',
    });
    expect(payload.constraints).toEqual({ cpu: '16 GB laptop', peak_ram_gb_max: 12 });
  });

  it('requires a decision before submitting', async () => {
    renderPanel(true);
    await screen.findByText(/No questions saved yet/);
    fireEvent.click(screen.getByRole('button', { name: 'Save question' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Describe the decision');
    expect(api.createQuestion).not.toHaveBeenCalled();
  });
});

describe('PaperCard project actions', () => {
  it('renders compare toggle and add-to-project when handlers are provided', () => {
    const onToggleCompare = vi.fn();
    const onAddToProject = vi.fn();
    render(
      <PaperCard
        paper={mockPaper}
        onToggleCompare={onToggleCompare}
        onAddToProject={onAddToProject}
        compareSelected={false}
      />,
    );
    fireEvent.click(screen.getByLabelText(/Select Dense Retrieval Study for comparison/));
    expect(onToggleCompare).toHaveBeenCalledWith(mockPaper);
    fireEvent.click(screen.getByRole('button', { name: '+ Project' }));
    expect(onAddToProject).toHaveBeenCalledWith(mockPaper);
  });

  it('omits project actions when handlers are absent', () => {
    render(<PaperCard paper={mockPaper} />);
    expect(screen.queryByText('+ Project')).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/for comparison/)).not.toBeInTheDocument();
  });
});
