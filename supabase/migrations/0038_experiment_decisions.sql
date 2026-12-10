-- Migration 0038: experiment plans, imported results, and decisions.
-- Additive (experiment-workspace §5/§6). Plan revisions, measurement
-- imports and human decisions are immutable once written: authenticated
-- roles get SELECT only, and triggers reject UPDATE/DELETE for every role
-- (corrections are new revisions/imports/decisions, never edits).
-- Rollback: supabase/rollbacks/0038_experiment_decisions.sql

BEGIN;

CREATE TABLE IF NOT EXISTS public.experiment_plans (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id UUID NOT NULL REFERENCES public.research_questions(id) ON DELETE CASCADE,
  claim_id UUID REFERENCES public.claims(id) ON DELETE SET NULL,
  revision_no INTEGER NOT NULL CHECK (revision_no >= 1),
  plan_revision TEXT NOT NULL,
  frozen_snapshot JSONB NOT NULL,
  mode TEXT NOT NULL DEFAULT 'exact' CHECK (mode IN ('exact', 'proxy')),
  criteria JSONB NOT NULL DEFAULT '{}'::JSONB,
  created_by UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  frozen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (question_id, revision_no)
);

CREATE INDEX IF NOT EXISTS idx_experiment_plans_question
  ON public.experiment_plans (question_id, revision_no DESC);

CREATE TABLE IF NOT EXISTS public.experiment_results (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  plan_id UUID NOT NULL REFERENCES public.experiment_plans(id) ON DELETE CASCADE,
  question_id UUID NOT NULL REFERENCES public.research_questions(id) ON DELETE CASCADE,
  import_hash TEXT NOT NULL,
  payload JSONB NOT NULL,
  evaluation JSONB NOT NULL,
  mode TEXT NOT NULL DEFAULT 'exact' CHECK (mode IN ('exact', 'proxy')),
  created_by UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (plan_id, import_hash)
);

CREATE INDEX IF NOT EXISTS idx_experiment_results_plan
  ON public.experiment_results (plan_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.decisions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id UUID NOT NULL REFERENCES public.research_questions(id) ON DELETE CASCADE,
  plan_id UUID REFERENCES public.experiment_plans(id) ON DELETE SET NULL,
  result_id UUID REFERENCES public.experiment_results(id) ON DELETE SET NULL,
  verdict TEXT NOT NULL CHECK (verdict IN ('adopt', 'defer', 'reject', 'inconclusive')),
  reason TEXT NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 4000),
  author_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_decisions_question
  ON public.decisions (question_id, created_at DESC);

CREATE OR REPLACE FUNCTION public.reject_immutable_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
  RAISE EXCEPTION 'immutable record: corrections require a new revision';
END;
$$;

DROP TRIGGER IF EXISTS experiment_plans_immutable ON public.experiment_plans;
CREATE TRIGGER experiment_plans_immutable
  BEFORE UPDATE OR DELETE ON public.experiment_plans
  FOR EACH ROW EXECUTE FUNCTION public.reject_immutable_mutation();

DROP TRIGGER IF EXISTS experiment_results_immutable ON public.experiment_results;
CREATE TRIGGER experiment_results_immutable
  BEFORE UPDATE OR DELETE ON public.experiment_results
  FOR EACH ROW EXECUTE FUNCTION public.reject_immutable_mutation();

DROP TRIGGER IF EXISTS decisions_immutable ON public.decisions;
CREATE TRIGGER decisions_immutable
  BEFORE UPDATE OR DELETE ON public.decisions
  FOR EACH ROW EXECUTE FUNCTION public.reject_immutable_mutation();

ALTER TABLE public.experiment_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.experiment_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.decisions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS experiment_plans_read ON public.experiment_plans;
CREATE POLICY experiment_plans_read ON public.experiment_plans
  FOR SELECT TO authenticated USING (EXISTS (
    SELECT 1 FROM public.research_questions q
    WHERE q.id = question_id AND public.can_access_project(q.project_id)
  ));

DROP POLICY IF EXISTS experiment_results_read ON public.experiment_results;
CREATE POLICY experiment_results_read ON public.experiment_results
  FOR SELECT TO authenticated USING (EXISTS (
    SELECT 1 FROM public.research_questions q
    WHERE q.id = question_id AND public.can_access_project(q.project_id)
  ));

DROP POLICY IF EXISTS decisions_read ON public.decisions;
CREATE POLICY decisions_read ON public.decisions
  FOR SELECT TO authenticated USING (EXISTS (
    SELECT 1 FROM public.research_questions q
    WHERE q.id = question_id AND public.can_access_project(q.project_id)
  ));

REVOKE ALL ON public.experiment_plans, public.experiment_results, public.decisions
  FROM PUBLIC, anon;
REVOKE INSERT, UPDATE, DELETE ON public.experiment_plans, public.experiment_results,
  public.decisions FROM authenticated;
GRANT SELECT ON public.experiment_plans, public.experiment_results, public.decisions
  TO authenticated;

COMMIT;
