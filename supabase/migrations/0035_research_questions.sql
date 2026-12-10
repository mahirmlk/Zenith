-- Migration 0035: research questions as the unit of project work.
-- Additive. A question records the decision, baseline, target metric,
-- dataset and optional constraints (CPU/RAM/time/cost as free-form JSON);
-- unknowns stay NULL rather than being invented.
-- Apply to staging first; verify role matrix (owner/editor/viewer/outsider)
-- and rollback per docs/MIGRATIONS_RUNBOOK.md.
-- Rollback: supabase/rollbacks/0035_research_questions.sql

BEGIN;

CREATE TABLE IF NOT EXISTS public.research_questions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
  created_by UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  decision_text TEXT NOT NULL CHECK (char_length(decision_text) BETWEEN 1 AND 2000),
  baseline TEXT CHECK (baseline IS NULL OR char_length(baseline) BETWEEN 1 AND 500),
  target_metric JSONB CHECK (
    target_metric IS NULL OR jsonb_typeof(target_metric) = 'object'
  ),
  dataset TEXT CHECK (dataset IS NULL OR char_length(dataset) BETWEEN 1 AND 500),
  constraints JSONB NOT NULL DEFAULT '{}'::JSONB CHECK (jsonb_typeof(constraints) = 'object'),
  status TEXT NOT NULL DEFAULT 'open'
    CHECK (status IN ('open', 'decided', 'archived')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_research_questions_project
  ON public.research_questions (project_id, created_at DESC);

ALTER TABLE public.research_questions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS research_questions_member_read ON public.research_questions;
CREATE POLICY research_questions_member_read ON public.research_questions
  FOR SELECT TO authenticated
  USING (public.can_access_project(project_id));

DROP POLICY IF EXISTS research_questions_editor_insert ON public.research_questions;
CREATE POLICY research_questions_editor_insert ON public.research_questions
  FOR INSERT TO authenticated
  WITH CHECK (
    public.can_write_project(project_id)
    AND created_by = auth.uid()
  );

DROP POLICY IF EXISTS research_questions_editor_update ON public.research_questions;
CREATE POLICY research_questions_editor_update ON public.research_questions
  FOR UPDATE TO authenticated
  USING (public.can_write_project(project_id))
  WITH CHECK (
    public.can_write_project(project_id)
    AND created_by = auth.uid()
  );

-- No DELETE policy: questions are archived via status, never hard-deleted
-- through authenticated PostgREST. The service role (API) and CASCADE from
-- projects/users still apply.
REVOKE ALL ON public.research_questions FROM PUBLIC, anon;
GRANT SELECT, INSERT, UPDATE ON public.research_questions TO authenticated;

COMMIT;
