'use client';

import Link from 'next/link';
import type { Route } from 'next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchNotifications, fetchWatchMatches, dismissWatchMatch, reopenWatchMatch, markNotificationRead, markNotificationsRead, type AppNotification, type WatchMatch } from '@/lib/monitoring-api';

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function safeHuggingFaceSourceUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'https:' && parsed.origin === 'https://huggingface.co' ? parsed.href : null;
  } catch {
    return null;
  }
}

export default function NotificationsPage() {
  const client = useQueryClient();
  const notifications = useQuery({ queryKey: ['notifications'], queryFn: fetchNotifications });
  const markAllRead = useMutation({
    mutationFn: markNotificationsRead,
    onSuccess: () => client.invalidateQueries({ queryKey: ['notifications'] }),
  });
  const markOneRead = useMutation({
    mutationFn: markNotificationRead,
    onSuccess: () => client.invalidateQueries({ queryKey: ['notifications'] }),
  });
  const watchMatches = useQuery({ queryKey: ['watch-matches'], queryFn: fetchWatchMatches });
  const dismissMatch = useMutation({
    mutationFn: dismissWatchMatch,
    onSuccess: () => client.invalidateQueries({ queryKey: ['watch-matches'] }),
  });
  const reopenMatch = useMutation({
    mutationFn: reopenWatchMatch,
    onSuccess: () => client.invalidateQueries({ queryKey: ['watch-matches'] }),
  });
  const unreadCount = (notifications.data ?? []).filter((item) => !item.read_at).length;
  const error = notifications.error instanceof Error ? notifications.error.message : null;

  return (
    <main className="page-shell max-w-3xl">
      <div className="pointer-events-none absolute inset-0 dot-grid text-ink-900" style={{ opacity: 0.02 }} />
      <div className="relative z-10">
        <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="page-title">Notifications</h1>
            <p className="page-description">In-app updates for papers matching your watchlists.</p>
          </div>
          <button
            type="button"
            disabled={unreadCount === 0 || markAllRead.isPending}
            onClick={() => markAllRead.mutate()}
            className="rounded-xl border border-zenith-border px-4 py-2.5 text-xs font-semibold text-ink-900 hover:bg-neutral-50 disabled:cursor-not-allowed disabled:opacity-50"
          >{markAllRead.isPending ? 'Marking read…' : 'Mark all as read'}</button>
        </header>

        {(watchMatches.data?.length ?? 0) > 0 && (
          <section aria-labelledby="watch-review-heading" className="mb-8">
            <h2 id="watch-review-heading" className="text-lg font-semibold text-ink-900">Needs review</h2>
            <p className="mt-1 text-sm text-zenith-muted">
              Changes that may affect a saved decision. Reviewing them never rewrites the decision itself.
            </p>
            <ul className="mt-3 space-y-3">
              {(watchMatches.data ?? []).map((match: WatchMatch) => (
                <li key={match.id} className="surface-card p-4">
                  <article>
                    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                      <h3 className="font-medium text-ink-900">
                        {match.kind === 'new_version' ? 'New version' : match.kind === 'comparable_study' ? 'New comparable study' : 'New paper'}
                        {match.paper_title ? `: ${match.paper_title}` : ''}
                      </h3>
                      <time className="text-xs text-zenith-muted" dateTime={match.created_at}>{formatDate(match.created_at)}</time>
                    </div>
                    <p className="mt-1 text-xs leading-5 text-zenith-muted">
                      Revision {match.paper_revision} · {match.status}
                      {match.question_decision ? <> · Affects: “{match.question_decision}” ({match.question_status})</> : ''}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                      <Link href={`/paper/${encodeURIComponent(match.paper_id)}`} className="text-xs font-semibold text-ink-900 underline underline-offset-4">Open paper</Link>
                      {match.project_id && <Link href={`/projects/${encodeURIComponent(match.project_id)}` as Route} className="text-xs font-semibold text-ink-900 underline underline-offset-4">Open project &amp; decision</Link>}
                      {match.status !== 'dismissed' ? (
                        <button type="button" onClick={() => dismissMatch.mutate(match.id)} disabled={dismissMatch.isPending} className="text-xs font-semibold text-ink-900 underline underline-offset-4 disabled:opacity-50">Dismiss</button>
                      ) : (
                        <button type="button" onClick={() => reopenMatch.mutate(match.id)} disabled={reopenMatch.isPending} className="text-xs font-semibold text-ink-900 underline underline-offset-4 disabled:opacity-50">Reopen for review</button>
                      )}
                    </div>
                  </article>
                </li>
              ))}
            </ul>
          </section>
        )}

        {notifications.isLoading && <p role="status" className="py-6 text-sm text-zenith-muted">Loading notifications…</p>}
        {error && <p role="alert" className="rounded-xl border border-neutral-200 bg-neutral-50 p-4 text-sm text-neutral-700">Could not load notifications: {error}</p>}
        {(markAllRead.error || markOneRead.error) && <p role="alert" className="mb-4 rounded-xl border border-neutral-200 bg-neutral-50 p-4 text-sm text-neutral-700">Could not update notification status. Please try again.</p>}
        {!notifications.isLoading && !error && (notifications.data?.length ?? 0) === 0 && (
          <div className="surface-card p-6 text-sm text-zenith-muted">No notifications yet. Create a watchlist to follow new matching papers.</div>
        )}
        <ul className="space-y-3">
          {(notifications.data ?? []).map((item: AppNotification) => (
            <li key={item.id} className={`surface-card flex gap-3 p-4 ${item.read_at ? '' : 'border-l-4 border-l-zenith-secondary'}`}>
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${item.read_at ? 'bg-transparent' : 'bg-zenith-secondary'}`} aria-hidden="true" />
              <article className="min-w-0 flex-1">
                <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                  <h2 className="font-medium text-ink-900">{item.title}</h2>
                  <time className="text-xs text-zenith-muted" dateTime={item.created_at}>{formatDate(item.created_at)}</time>
                </div>
                {item.body && <p className="mt-1 text-sm leading-6 text-zenith-body">{item.body}</p>}
                {item.reason_code === 'benchmark_result_observed' && <p className="mt-2 text-xs leading-5 text-zenith-muted">The first successful poll seeds a baseline silently. Later notifications report only HF verified result observations among the top 100. HF does not provide change timestamps, and HF verification does not establish scientific validity.</p>}
                {item.reason_text && <p className="mt-2 text-xs leading-5 text-zenith-muted"><span className="font-semibold text-ink-900">Why you received this:</span> {item.reason_text}</p>}
                {item.project_relevance_text && <p className="mt-2 text-xs leading-5 text-zenith-muted"><span className="font-semibold text-ink-900">Project relevance:</span> {item.project_relevance_text}</p>}
                {item.paper_id && <Link href={`/paper/${encodeURIComponent(item.paper_id)}`} className="mt-2 inline-block text-xs font-semibold text-ink-900 underline underline-offset-4">Open paper</Link>}
                {item.project_id && <Link href={`/projects/${encodeURIComponent(item.project_id)}` as Route} className="mt-2 inline-block text-xs font-semibold text-ink-900 underline underline-offset-4">Open linked project</Link>}
                {safeHuggingFaceSourceUrl(item.source_url) && <a href={safeHuggingFaceSourceUrl(item.source_url)!} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block text-xs font-semibold text-ink-900 underline underline-offset-4">View HF verified result</a>}
                {!item.read_at && <button type="button" onClick={() => markOneRead.mutate(item.id)} disabled={markOneRead.isPending} className="mt-2 block text-xs font-semibold text-ink-900 underline underline-offset-4 disabled:cursor-wait disabled:opacity-60" aria-label={`Mark ${item.title} as read`}>Mark as read</button>}
              </article>
            </li>
          ))}
        </ul>
        {!notifications.isLoading && !error && (notifications.data?.length ?? 0) === 50 && <p className="mt-4 text-center text-xs text-zenith-muted">Showing the 50 most recent notifications.</p>}
      </div>
    </main>
  );
}
