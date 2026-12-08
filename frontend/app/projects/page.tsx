'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import type { Route } from 'next';
import { useRouter } from 'next/navigation';
import { getJWT } from '@/lib/auth';

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

interface Project {
  id: string;
  title: string;
  description?: string | null;
}

interface ReceivedInvitation {
  id: string;
  project_id: string;
  project_title: string;
  role: 'viewer' | 'editor';
  expires_at: string;
}

interface AcceptedInvitation {
  status: 'accepted';
  project_id: string;
}

export default function ProjectsPage() {
  const router = useRouter();
  const [projects, setProjects] = useState<Project[]>([]);
  const [receivedInvitations, setReceivedInvitations] = useState<ReceivedInvitation[]>([]);
  const [title, setTitle] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [invitationError, setInvitationError] = useState<string | null>(null);
  const [acceptingInvitation, setAcceptingInvitation] = useState<string | null>(null);

  async function load() {
    const token = await getJWT();
    const headers: HeadersInit = token ? { Authorization: `Bearer ${token}` } : {};
    const [projectsResponse, invitationsResponse] = await Promise.all([
      fetch(`${API_BASE}/api/projects`, { headers }),
      fetch(`${API_BASE}/api/project-invitations/received`, { headers }),
    ]);
    if (projectsResponse.ok) setProjects(await projectsResponse.json());
    else setError(`Failed to load projects (${projectsResponse.status})`);
    if (invitationsResponse.ok) setReceivedInvitations(await invitationsResponse.json());
    else setInvitationError(`Could not load project invitations (${invitationsResponse.status}).`);
  }

  useEffect(() => {
    load().catch(() => setError('Failed to load projects'));
  }, []);

  async function create() {
    if (!title.trim()) return;
    const token = await getJWT();
    const res = await fetch(`${API_BASE}/api/projects`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ title }),
    });
    if (res.ok) {
      setTitle('');
      await load();
    } else {
      setError(`Failed to create project (${res.status})`);
    }
  }

  async function acceptInvitation(invitation: ReceivedInvitation) {
    setInvitationError(null);
    setAcceptingInvitation(invitation.id);
    try {
      const token = await getJWT();
      if (!token) throw new Error('Sign in with the invited email address to accept this invitation.');
      const response = await fetch(
        `${API_BASE}/api/project-invitations/${encodeURIComponent(invitation.id)}/accept`,
        { method: 'POST', headers: { Authorization: `Bearer ${token}` } },
      );
      if (!response.ok) {
        let detail = `Could not accept invitation (${response.status}).`;
        try {
          const body = await response.json() as { detail?: string };
          if (body.detail) detail = body.detail;
        } catch { /* Keep the status-based message. */ }
        throw new Error(detail);
      }
      const result = await response.json() as AcceptedInvitation;
      if (result.status !== 'accepted' || result.project_id !== invitation.project_id) {
        throw new Error('The server returned an invalid invitation result. Refresh and try again.');
      }
      router.push(`/projects/${encodeURIComponent(result.project_id)}` as Route);
    } catch (acceptError) {
      setInvitationError(acceptError instanceof Error ? acceptError.message : 'Could not accept invitation.');
    } finally {
      setAcceptingInvitation(null);
    }
  }

  return (
    <main className="page-shell max-w-4xl">
      <header className="mb-10">
        <h1 className="page-title">Projects</h1>
        <p className="page-description">Keep papers, notes, and evidence together as a question develops.</p>
      </header>
      <section className="mb-8" aria-labelledby="received-invitations-heading">
        <h2 id="received-invitations-heading" className="mb-3 text-lg font-semibold">Project invitations</h2>
        {invitationError && <p className="mb-3 rounded bg-neutral-50 p-2 text-sm text-neutral-700" role="alert">{invitationError}</p>}
        {receivedInvitations.length > 0 ? (
          <ul className="space-y-2">
            {receivedInvitations.map((invitation) => (
          <li key={invitation.id} className="surface-card flex flex-wrap items-center justify-between gap-3 p-4">
                <div>
                  <p className="font-medium">{invitation.project_title}</p>
                  <p className="mt-1 text-sm text-neutral-600">Invited as {invitation.role}; expires {new Date(invitation.expires_at).toLocaleDateString()}.</p>
                </div>
                <button
                  type="button"
                  onClick={() => acceptInvitation(invitation)}
                  disabled={acceptingInvitation !== null}
                  className="min-h-10 rounded-full bg-neutral-950 px-5 text-sm font-medium text-white transition hover:bg-neutral-800 disabled:cursor-wait disabled:opacity-60"
                  aria-label={`Accept invitation to ${invitation.project_title}`}
                >
                  {acceptingInvitation === invitation.id ? 'Accepting…' : 'Accept invitation'}
                </button>
              </li>
            ))}
          </ul>
        ) : !invitationError ? (
          <p className="text-sm text-gray-500">No pending invitations for your verified account email.</p>
        ) : null}
      </section>
      {error && <p className="mb-3 rounded bg-neutral-50 p-2 text-sm text-neutral-700">{error}</p>}
      <div className="surface-card mb-8 flex flex-wrap gap-3 p-4">
        <input
          aria-label="Project title"
          className="min-w-[220px] flex-1 rounded-xl border border-neutral-300 bg-white px-4 py-3 text-sm text-neutral-950 placeholder:text-neutral-400 focus:border-neutral-500 focus:outline-none focus:ring-2 focus:ring-neutral-200"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="New project title"
        />
        <button className="min-h-11 rounded-full bg-neutral-950 px-5 text-sm font-medium text-white transition hover:bg-neutral-800" onClick={create}>
          Create project
        </button>
      </div>
      <ul className="space-y-2">
        {projects.map((p) => (
          <li key={p.id} className="surface-card p-5 transition-colors hover:bg-neutral-50">
            <Link href={`/projects/${encodeURIComponent(p.id)}` as Route} className="text-lg font-semibold tracking-tight text-neutral-950 underline-offset-4 hover:underline">
              {p.title}
            </Link>
            {p.description && <p className="mt-1 text-sm text-neutral-600">{p.description}</p>}
          </li>
        ))}
      </ul>
      {projects.length === 0 && !error && <p className="text-sm text-gray-500">No projects yet.</p>}
    </main>
  );
}
