'use client';

import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'next/navigation';
import type { Route } from 'next';
import { attachPaperToProject, fetchProjects } from '@/lib/api';
import type { Paper } from '@/types';

interface AddToProjectDialogProps {
  papers: Paper[];
  open: boolean;
  onClose: () => void;
  /** Called after every paper was attached; receives the project id. */
  onAttached?: (projectId: string) => void;
}

/**
 * Attach one or more papers to a chosen project. Papers discovered by live
 * search are persisted by the API before linking, so this also works for
 * papers that only exist in feed/search results.
 */
export function AddToProjectDialog({ papers, open, onClose, onAttached }: AddToProjectDialogProps) {
  const router = useRouter();
  const [selectedProject, setSelectedProject] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const projectsQuery = useQuery({
    queryKey: ['projects'],
    queryFn: fetchProjects,
    enabled: open,
  });

  useEffect(() => {
    if (!open) return;
    setError(null);
    setBusy(false);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open || papers.length === 0) return null;

  const projects = projectsQuery.data ?? [];
  const writable = projects.filter((p) => p.current_role !== 'viewer');

  const handleAttach = async () => {
    if (!selectedProject || busy) return;
    setBusy(true);
    setError(null);
    try {
      for (const paper of papers) {
        await attachPaperToProject(selectedProject, paper);
      }
      onAttached?.(selectedProject);
      onClose();
      if (!onAttached) {
        router.push(`/projects/${encodeURIComponent(selectedProject)}` as Route);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add to project. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="presentation">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-to-project-title"
        className="w-full max-w-md rounded-2xl bg-white p-6 shadow-soft"
      >
        <h2 id="add-to-project-title" className="text-lg font-semibold text-ink-900">
          Add {papers.length === 1 ? 'paper' : `${papers.length} papers`} to a project
        </h2>
        <p className="mt-1 text-sm text-zenith-muted">
          {papers.length === 1
            ? papers[0].title
            : 'Selected papers will be attached as project sources for comparison.'}
        </p>

        {projectsQuery.isLoading ? (
          <p className="mt-4 text-sm text-zenith-muted">Loading projects…</p>
        ) : writable.length === 0 ? (
          <p className="mt-4 text-sm text-zenith-muted">
            No writable projects yet. Create a project first, then add papers to it.
          </p>
        ) : (
          <div className="mt-4">
            <label htmlFor="add-to-project-select" className="block text-xs font-semibold uppercase tracking-wide text-zenith-muted">
              Project
            </label>
            <select
              id="add-to-project-select"
              value={selectedProject}
              onChange={(e) => setSelectedProject(e.target.value)}
              className="mt-1 w-full rounded-xl border border-zenith-border bg-white px-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-1 focus:ring-zenith-secondary"
            >
              <option value="">Choose a project…</option>
              {writable.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.title}
                </option>
              ))}
            </select>
          </div>
        )}

        {error && (
          <p role="alert" className="mt-3 text-sm font-medium text-red-700">
            {error}
          </p>
        )}

        <div className="mt-6 flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-zenith-border px-4 py-2 text-sm font-semibold text-ink-900 hover:bg-zenith-surface"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleAttach}
            disabled={!selectedProject || busy || writable.length === 0}
            className="rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white shadow-button transition hover:bg-ink-800 disabled:opacity-50"
          >
            {busy ? 'Adding…' : 'Add to project'}
          </button>
        </div>
      </div>
    </div>
  );
}
