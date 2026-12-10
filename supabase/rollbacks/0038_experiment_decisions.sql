-- Rollback for migration 0038 (experiment decisions).
-- Preconditions: stop API writers first. Drops plans, imported results and
-- decisions recorded since 0038. Questions, claims and runs are untouched.

BEGIN;

DROP TABLE IF EXISTS public.decisions;
DROP TABLE IF EXISTS public.experiment_results;
DROP TRIGGER IF EXISTS experiment_plans_immutable ON public.experiment_plans;
DROP TABLE IF EXISTS public.experiment_plans;
DROP FUNCTION IF EXISTS public.reject_immutable_mutation();

COMMIT;
