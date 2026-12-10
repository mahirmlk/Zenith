/// <reference types="vitest/globals" />
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import NotificationsPage from '@/app/notifications/page';
import * as monitoring from '@/lib/monitoring-api';

vi.mock('@/lib/monitoring-api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/monitoring-api')>();
  return {
    ...actual,
    fetchNotifications: vi.fn(),
    fetchWatchMatches: vi.fn(),
    dismissWatchMatch: vi.fn(),
    reopenWatchMatch: vi.fn(),
    markNotificationsRead: vi.fn(),
    markNotificationRead: vi.fn(),
  };
});

const match = {
  id: 'match-1',
  kind: 'comparable_study' as const,
  status: 'notified' as const,
  paper_id: 'arxiv:1',
  paper_title: 'Transformer Models Revised',
  paper_revision: 'v2',
  question_id: 'q-1',
  question_decision: 'Keep the transformer?',
  question_status: 'open',
  project_id: 'project-1',
  created_at: '2026-12-10T00:00:00Z',
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <NotificationsPage />
    </QueryClientProvider>,
  );
}

describe('NotificationsPage watch review', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(monitoring.fetchNotifications).mockResolvedValue([]);
    vi.mocked(monitoring.fetchWatchMatches).mockResolvedValue([match]);
    vi.mocked(monitoring.dismissWatchMatch).mockResolvedValue({ ...match, status: 'dismissed' });
    vi.mocked(monitoring.reopenWatchMatch).mockResolvedValue({ ...match, status: 'reopened' });
  });

  it('shows a comparable-study match linked to its question', async () => {
    renderPage();
    expect(await screen.findByText(/New comparable study/)).toBeInTheDocument();
    expect(screen.getByText(/Keep the transformer\?/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open project & decision' })).toHaveAttribute(
      'href',
      '/projects/project-1',
    );
  });

  it('dismisses a match for review', async () => {
    renderPage();
    await screen.findByText(/New comparable study/);
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    await waitFor(() =>
      expect(vi.mocked(monitoring.dismissWatchMatch).mock.calls[0]?.[0]).toBe('match-1'),
    );
  });

  it('hides the review section when there are no open matches', async () => {
    vi.mocked(monitoring.fetchWatchMatches).mockResolvedValue([]);
    renderPage();
    await screen.findByText(/No notifications yet/);
    expect(screen.queryByText('Needs review')).not.toBeInTheDocument();
  });
});
