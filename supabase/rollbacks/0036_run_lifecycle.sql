-- Rollback for migration 0036 (run lifecycle).
-- Preconditions: stop all workers and API replicas first, and export any
-- run history/budget counters still needed. Restores the pre-0036 shape:
-- Redis-lease ownership and Redis search budgets. Dropping the columns
-- below discards lease/attempt/usage metadata recorded since 0036.

BEGIN;

DROP FUNCTION IF EXISTS public.create_search_run_with_budget(UUID, UUID, TEXT, TEXT, TEXT, TEXT, JSONB, INTEGER, INTEGER);
DROP FUNCTION IF EXISTS public.finalize_run_atomic(UUID, TEXT, TEXT, JSONB, TEXT, TEXT, JSONB);
DROP FUNCTION IF EXISTS public.append_run_event_guarded(UUID, TEXT, TEXT, JSONB);
DROP FUNCTION IF EXISTS public.release_run_lease(UUID, TEXT);
DROP FUNCTION IF EXISTS public.renew_run_lease(UUID, TEXT, INTEGER);
DROP FUNCTION IF EXISTS public.claim_research_run(UUID, TEXT, INTEGER);
DROP TABLE IF EXISTS public.search_budget_counters;
DROP INDEX IF EXISTS public.idx_research_runs_claimable;
ALTER TABLE public.research_runs
  DROP COLUMN IF EXISTS artifact_ref,
  DROP COLUMN IF EXISTS usage,
  DROP COLUMN IF EXISTS terminal_reason,
  DROP COLUMN IF EXISTS max_attempts,
  DROP COLUMN IF EXISTS attempt,
  DROP COLUMN IF EXISTS lease_expires_at,
  DROP COLUMN IF EXISTS lease_owner,
  DROP COLUMN IF EXISTS input_snapshot,
  DROP COLUMN IF EXISTS request_hash,
  DROP COLUMN IF EXISTS task;

COMMIT;
