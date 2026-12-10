'use client';

import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchClaimEvidence, reviewClaim } from '@/lib/api';

interface EvidenceDrawerProps {
  claimId: string | null;
  canWrite: boolean;
  onClose: () => void;
  onReviewed?: () => void;
}

const inputClass =
  'w-full rounded-xl border border-zenith-border bg-white px-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-1 focus:ring-zenith-secondary';

/**
 * Exact-evidence drawer (experiment-workspace §3): shows the verbatim
 * excerpt and its locator, whether it re-verified against stored chunk
 * text, and a correction form that preserves the original value.
 */
export function EvidenceDrawer({ claimId, canWrite, onClose, onReviewed }: EvidenceDrawerProps) {
  const queryClient = useQueryClient();
  const [correctedValue, setCorrectedValue] = useState('');
  const [correctedUnit, setCorrectedUnit] = useState('');
  const [note, setNote] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const evidenceQuery = useQuery({
    queryKey: ['claim-evidence', claimId],
    queryFn: () => fetchClaimEvidence(claimId as string),
    enabled: Boolean(claimId),
  });

  useEffect(() => {
    if (!claimId) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [claimId, onClose]);

  const reviewMutation = useMutation({
    mutationFn: async (action: 'confirm' | 'correct' | 'dispute') => {
      if (!claimId) throw new Error('No claim selected');
      return reviewClaim(claimId, {
        action,
        note: note.trim() || null,
        corrected_value:
          action === 'correct' ? Number(correctedValue) : null,
        corrected_unit: action === 'correct' ? correctedUnit.trim() || null : null,
      });
    },
    onSuccess: () => {
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ['claim-evidence', claimId] });
      void queryClient.invalidateQueries({ queryKey: ['question'] });
      onReviewed?.();
      onClose();
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : 'Could not save the review.');
    },
  });

  if (!claimId) return null;

  const submitReview = (action: 'confirm' | 'correct' | 'dispute') => (event: FormEvent) => {
    event.preventDefault();
    if (action === 'correct' && (correctedValue.trim() === '' || !Number.isFinite(Number(correctedValue)))) {
      setFormError('Enter a numeric corrected value, or choose confirm/dispute instead.');
      return;
    }
    setFormError(null);
    reviewMutation.mutate(action);
  };

  const data = evidenceQuery.data;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40" role="presentation">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="evidence-drawer-title"
        className="h-full w-full max-w-lg overflow-y-auto bg-white p-6 shadow-soft"
      >
        <div className="flex items-start justify-between gap-3">
          <h2 id="evidence-drawer-title" className="text-lg font-semibold text-ink-900">
            Source evidence
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-zenith-border px-3 py-1.5 text-sm font-semibold text-ink-900 hover:bg-zenith-surface"
          >
            Close
          </button>
        </div>

        {evidenceQuery.isLoading ? (
          <p className="mt-4 text-sm text-zenith-muted">Loading exact evidence…</p>
        ) : evidenceQuery.isError || !data ? (
          <p role="alert" className="mt-4 text-sm font-medium text-red-700">
            Could not load evidence for this claim.
          </p>
        ) : (
          <>
            <p className="mt-3 text-sm text-zenith-body">“{data.claim_text}”</p>
            <p className="mt-1 text-[12px] text-zenith-muted">
              Provenance: {data.provenance} · status: {data.status}
              {data.value_numeric !== null ? ` · value ${data.value_numeric}${data.unit ? ` ${data.unit}` : ''}` : ''}
            </p>

            <div className="mt-4 space-y-3">
              {data.evidence.length === 0 ? (
                <p className="text-sm text-zenith-muted">No stored evidence spans for this claim.</p>
              ) : (
                data.evidence.map((item) => (
                  <article key={item.id} className="rounded-xl border border-zenith-border p-3">
                    <p className="text-sm leading-6 text-ink-900">“{item.excerpt}”</p>
                    <p className="mt-2 text-[12px] text-zenith-muted">
                      {item.paper_title ?? item.paper_id ?? 'Project document'}
                      {' · '}
                      {item.verified ? 'excerpt verified against stored text' : 'excerpt NOT verified'}
                      {item.locator ? ` · locator ${JSON.stringify(item.locator)}` : ''}
                    </p>
                  </article>
                ))
              )}
            </div>

            {canWrite && (
              <form className="mt-6 space-y-3" aria-label="Review this claim">
                <h3 className="text-sm font-semibold text-ink-900">Review this claim</h3>
                <p className="text-[12px] text-zenith-muted">
                  Corrections keep the original value in the review history with your name
                  and timestamp.
                </p>
                <div>
                  <label htmlFor="review-note" className="block text-xs font-semibold uppercase tracking-wide text-zenith-muted">
                    Note (optional)
                  </label>
                  <textarea id="review-note" value={note} onChange={(e) => setNote(e.target.value)} rows={2} className={inputClass} />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="review-corrected-value" className="block text-xs font-semibold uppercase tracking-wide text-zenith-muted">
                      Corrected value
                    </label>
                    <input id="review-corrected-value" value={correctedValue} onChange={(e) => setCorrectedValue(e.target.value)} inputMode="decimal" className={inputClass} />
                  </div>
                  <div>
                    <label htmlFor="review-corrected-unit" className="block text-xs font-semibold uppercase tracking-wide text-zenith-muted">
                      Corrected unit
                    </label>
                    <input id="review-corrected-unit" value={correctedUnit} onChange={(e) => setCorrectedUnit(e.target.value)} className={inputClass} />
                  </div>
                </div>
                {formError && (
                  <p role="alert" className="text-sm font-medium text-red-700">
                    {formError}
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <button type="submit" onClick={submitReview('confirm')} disabled={reviewMutation.isPending} className="rounded-xl border border-zenith-border px-4 py-2 text-sm font-semibold text-ink-900 hover:bg-zenith-surface disabled:opacity-50">
                    Confirm
                  </button>
                  <button type="submit" onClick={submitReview('correct')} disabled={reviewMutation.isPending} className="rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white shadow-button hover:bg-ink-800 disabled:opacity-50">
                    Save correction
                  </button>
                  <button type="submit" onClick={submitReview('dispute')} disabled={reviewMutation.isPending} className="rounded-xl border border-red-200 px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50">
                    Dispute
                  </button>
                </div>
              </form>
            )}
          </>
        )}
      </div>
    </div>
  );
}
