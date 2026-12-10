'use client';

import type { InvestigationRow } from '@/lib/api';

interface EvidenceComparisonTableProps {
  rows: InvestigationRow[];
  baseline: string | null;
  winnerPaperId: string | null;
  winnerReason: string | null;
  mismatches: Record<string, string[]>;
  onOpenEvidence: (claimId: string) => void;
}

function conditionText(row: InvestigationRow, key: string): string {
  const value = row.condition?.[key];
  return value === null || value === undefined || value === '' ? 'not reported' : String(value);
}

function statusLabel(row: InvestigationRow): string {
  switch (row.status) {
    case 'reported':
      return 'reported';
    case 'abstract_only':
      return 'abstract only';
    case 'extraction_failed':
      return 'extraction failed';
    default:
      return 'not reported';
  }
}

/**
 * One row per paper/source with conditions as columns
 * (experiment-workspace §3). Values open the evidence drawer; a winner is
 * only ever shown when the backend comparison rules declared one under
 * matched conditions with a matched baseline.
 */
export function EvidenceComparisonTable({
  rows,
  baseline,
  winnerPaperId,
  winnerReason,
  mismatches,
  onOpenEvidence,
}: EvidenceComparisonTableProps) {
  if (rows.length === 0) {
    return (
      <p className="mt-3 text-sm text-zenith-muted">
        No evidence rows yet. Run an investigation to compare the attached sources.
      </p>
    );
  }

  return (
    <div className="mt-4 space-y-3">
      {winnerPaperId ? (
        <p role="status" className="rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-900">
          Winner under matched conditions: <strong>{rows.find((r) => r.paper_id === winnerPaperId)?.title ?? winnerPaperId}</strong>
          {winnerReason ? ` (${winnerReason})` : ''}
        </p>
      ) : (
        <p role="status" className="rounded-xl border border-zenith-border bg-zenith-surface px-4 py-3 text-sm text-zenith-body">
          No winner declared{winnerReason ? `: ${winnerReason}` : ''}. Results are shown
          side by side with their conditions; mismatched setups are not ranked against
          each other.
        </p>
      )}

      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-left text-[13px]">
          <thead>
            <tr className="border-b border-zenith-border text-zenith-muted">
              <th className="py-2 pr-3 font-semibold">Paper</th>
              <th className="py-2 pr-3 font-semibold">Dataset</th>
              <th className="py-2 pr-3 font-semibold">Split</th>
              <th className="py-2 pr-3 font-semibold">Metric</th>
              <th className="py-2 pr-3 font-semibold">Baseline</th>
              <th className="py-2 pr-3 font-semibold">Result</th>
              <th className="py-2 pr-3 font-semibold">Compute</th>
              <th className="py-2 pr-3 font-semibold">Limitations</th>
              <th className="py-2 pr-3 font-semibold">Code</th>
              <th className="py-2 font-semibold">Evidence</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const mismatch = row.paper_id ? mismatches[row.paper_id] : undefined;
              return (
                <tr key={`${row.paper_id ?? row.document_id ?? row.title}`} className="border-b border-zenith-border/60 align-top">
                  <td className="py-2 pr-3 font-medium text-ink-900">
                    {row.title}
                    <span className="mt-0.5 block text-[11px] font-normal text-zenith-muted">
                      {statusLabel(row)}
                      {row.evidence_status === 'abstract_only' && row.status === 'reported'
                        ? ' · abstract only'
                        : ''}
                    </span>
                    {mismatch && mismatch.length > 0 && (
                      <span className="mt-0.5 block text-[11px] font-normal text-amber-800">
                        Not comparable: {mismatch.join(', ')}
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-3">{conditionText(row, 'dataset')}</td>
                  <td className="py-2 pr-3">{conditionText(row, 'split')}</td>
                  <td className="py-2 pr-3">{conditionText(row, 'metric_name')}</td>
                  <td className="py-2 pr-3">{baseline ?? 'not reported'}</td>
                  <td className="py-2 pr-3 font-semibold text-ink-900">
                    {row.value !== null && row.value !== undefined
                      ? `${row.value}${row.unit ? ` ${row.unit}` : ''}`
                      : 'not reported'}
                  </td>
                  <td className="py-2 pr-3">{conditionText(row, 'compute')}</td>
                  <td className="py-2 pr-3">{conditionText(row, 'limitations')}</td>
                  <td className="py-2 pr-3">unverified</td>
                  <td className="py-2">
                    {row.claim_id ? (
                      <button
                        type="button"
                        onClick={() => onOpenEvidence(row.claim_id as string)}
                        className="font-semibold text-zenith-secondary underline-offset-2 hover:underline"
                      >
                        View source
                      </button>
                    ) : (
                      <span className="text-zenith-muted">—</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
