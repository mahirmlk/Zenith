-- Migration 0039: watch matches linked to questions/decisions.
-- Additive (experiment-workspace §6/§7, §3 Return later). One row per
-- meaningful change per watch (unique watch + change identifier); a
-- scheduled ingestion creates matches idempotently, links the affected
-- question when the watch belongs to a project, and never rewrites an
-- accepted decision — matches only move pending -> notified ->
-- dismissed/reopened through review actions.
-- Rollback: supabase/rollbacks/0039_watch_matches.sql

BEGIN;

CREATE TABLE IF NOT EXISTS public.watch_matches (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  watchlist_id UUID NOT NULL REFERENCES public.watchlists(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  paper_id TEXT NOT NULL REFERENCES public.papers(id) ON DELETE CASCADE,
  paper_revision TEXT NOT NULL,
  change_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('new_paper', 'new_version', 'comparable_study')),
  question_id UUID REFERENCES public.research_questions(id) ON DELETE SET NULL,
  notification_id UUID REFERENCES public.notifications(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'notified', 'dismissed', 'reopened')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (watchlist_id, change_id)
);

CREATE INDEX IF NOT EXISTS idx_watch_matches_user_status
  ON public.watch_matches (user_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_watch_matches_question
  ON public.watch_matches (question_id, created_at DESC);

ALTER TABLE public.watch_matches ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS watch_matches_owner_read ON public.watch_matches;
CREATE POLICY watch_matches_owner_read ON public.watch_matches
  FOR SELECT TO authenticated USING (user_id = auth.uid());

REVOKE ALL ON public.watch_matches FROM PUBLIC, anon;
REVOKE INSERT, UPDATE, DELETE ON public.watch_matches FROM authenticated;
GRANT SELECT ON public.watch_matches TO authenticated;

COMMIT;
