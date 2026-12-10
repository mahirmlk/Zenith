-- Migration 0036: durable run lifecycle (experiment-workspace §6/§7).
-- Postgres becomes the ownership basis for run execution: rows are claimed
-- atomically with a renewable lease and bounded attempts, terminal state and
-- its final event commit together, writes from expired attempts are
-- rejected, and search budget reservation + run creation share one
-- transaction. Redis remains the queue/signal layer only.
-- Apply to staging first and exercise concurrent claims, lease expiry,
-- budget exhaustion, cancellation, and recovery before production.
-- Rollback: supabase/rollbacks/0036_run_lifecycle.sql (stop workers first).

BEGIN;

ALTER TABLE public.research_runs
  ADD COLUMN IF NOT EXISTS task TEXT NOT NULL DEFAULT 'search',
  ADD COLUMN IF NOT EXISTS request_hash TEXT,
  ADD COLUMN IF NOT EXISTS input_snapshot JSONB,
  ADD COLUMN IF NOT EXISTS lease_owner TEXT,
  ADD COLUMN IF NOT EXISTS lease_expires_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS attempt INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS max_attempts INTEGER NOT NULL DEFAULT 3,
  ADD COLUMN IF NOT EXISTS terminal_reason TEXT,
  ADD COLUMN IF NOT EXISTS usage JSONB NOT NULL DEFAULT '{}'::JSONB,
  ADD COLUMN IF NOT EXISTS artifact_ref TEXT;

CREATE INDEX IF NOT EXISTS idx_research_runs_claimable
  ON public.research_runs (status, lease_expires_at);

CREATE TABLE IF NOT EXISTS public.search_budget_counters (
  user_id UUID NOT NULL,
  day DATE NOT NULL,
  namespace TEXT NOT NULL DEFAULT 'search',
  count INTEGER NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, day, namespace)
);

ALTER TABLE public.search_budget_counters ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.search_budget_counters FROM PUBLIC, anon, authenticated;

-- Atomic claim: only a pending run, or a running run whose lease expired,
-- can be claimed, and only while attempts remain.
CREATE OR REPLACE FUNCTION public.claim_research_run(
  p_run_id UUID,
  p_worker TEXT,
  p_lease_seconds INTEGER
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_count INTEGER;
BEGIN
  IF p_run_id IS NULL OR p_worker IS NULL THEN
    RETURN FALSE;
  END IF;
  UPDATE public.research_runs
  SET status = 'running',
      started = TRUE,
      lease_owner = p_worker,
      lease_expires_at = now() + make_interval(secs => GREATEST(COALESCE(p_lease_seconds, 90), 1)),
      attempt = attempt + 1,
      updated_at = now()
  WHERE id = p_run_id
    AND status NOT IN ('complete', 'failed', 'cancelled')
    AND (lease_expires_at IS NULL OR lease_expires_at < now())
    AND attempt < max_attempts;
  GET DIAGNOSTICS v_count = ROW_COUNT;
  RETURN v_count > 0;
END;
$$;

CREATE OR REPLACE FUNCTION public.renew_run_lease(
  p_run_id UUID,
  p_worker TEXT,
  p_lease_seconds INTEGER
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_count INTEGER;
BEGIN
  IF p_run_id IS NULL OR p_worker IS NULL THEN
    RETURN FALSE;
  END IF;
  UPDATE public.research_runs
  SET lease_expires_at = now() + make_interval(secs => GREATEST(COALESCE(p_lease_seconds, 90), 1)),
      updated_at = now()
  WHERE id = p_run_id
    AND lease_owner = p_worker
    AND lease_expires_at > now()
    AND status = 'running';
  GET DIAGNOSTICS v_count = ROW_COUNT;
  RETURN v_count > 0;
END;
$$;

CREATE OR REPLACE FUNCTION public.release_run_lease(
  p_run_id UUID,
  p_worker TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_count INTEGER;
BEGIN
  IF p_run_id IS NULL OR p_worker IS NULL THEN
    RETURN FALSE;
  END IF;
  UPDATE public.research_runs
  SET lease_owner = NULL,
      lease_expires_at = NULL,
      updated_at = now()
  WHERE id = p_run_id
    AND lease_owner = p_worker
    AND status = 'running';
  GET DIAGNOSTICS v_count = ROW_COUNT;
  RETURN v_count > 0;
END;
$$;

-- Event append guarded by lease ownership. A null worker keeps the legacy
-- behaviour for non-worker writers (cancellation, probes).
CREATE OR REPLACE FUNCTION public.append_run_event_guarded(
  p_run_id UUID,
  p_worker TEXT,
  p_kind TEXT,
  p_payload JSONB DEFAULT '{}'::JSONB
)
RETURNS TABLE(sequence INTEGER, kind TEXT, safe_payload JSONB, created_at TIMESTAMPTZ)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_next INTEGER;
  v_allowed BOOLEAN;
BEGIN
  PERFORM 1 FROM public.research_runs WHERE id = p_run_id FOR UPDATE;
  IF NOT FOUND THEN
    RETURN;
  END IF;
  SELECT COALESCE(p_worker IS NULL OR (
    lease_owner = p_worker AND lease_expires_at > now() AND status = 'running'
  ), FALSE) INTO v_allowed FROM public.research_runs WHERE id = p_run_id;
  IF NOT COALESCE(v_allowed, FALSE) THEN
    RETURN;
  END IF;
  SELECT COALESCE(MAX(e.sequence), 0) + 1 INTO v_next
  FROM public.run_events e WHERE e.run_id = p_run_id;
  RETURN QUERY
  INSERT INTO public.run_events (run_id, sequence, kind, safe_payload)
  VALUES (p_run_id, v_next, p_kind, COALESCE(p_payload, '{}'::JSONB))
  RETURNING run_events.sequence, run_events.kind, run_events.safe_payload, run_events.created_at;
END;
$$;

-- Terminal transition + final event in one transaction. A worker finalize
-- requires a live lease; a null worker (cancellation endpoint) may finalize
-- any non-terminal run. Already-terminal runs are never rewritten.
CREATE OR REPLACE FUNCTION public.finalize_run_atomic(
  p_run_id UUID,
  p_worker TEXT,
  p_status TEXT,
  p_results JSONB,
  p_terminal_reason TEXT,
  p_event_kind TEXT,
  p_event_payload JSONB
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_count INTEGER;
  v_next INTEGER;
BEGIN
  IF p_status NOT IN ('complete', 'failed', 'cancelled') THEN
    RAISE EXCEPTION 'Invalid terminal status';
  END IF;
  PERFORM 1 FROM public.research_runs WHERE id = p_run_id FOR UPDATE;
  IF NOT FOUND THEN
    RETURN FALSE;
  END IF;
  UPDATE public.research_runs
  SET status = p_status,
      results = COALESCE(p_results, results),
      terminal_reason = p_terminal_reason,
      lease_owner = NULL,
      lease_expires_at = NULL,
      updated_at = now()
  WHERE id = p_run_id
    AND status NOT IN ('complete', 'failed', 'cancelled')
    AND (p_worker IS NULL OR (lease_owner = p_worker AND lease_expires_at > now()));
  GET DIAGNOSTICS v_count = ROW_COUNT;
  IF v_count = 0 THEN
    RETURN FALSE;
  END IF;
  SELECT COALESCE(MAX(e.sequence), 0) + 1 INTO v_next
  FROM public.run_events e WHERE e.run_id = p_run_id;
  INSERT INTO public.run_events (run_id, sequence, kind, safe_payload)
  VALUES (p_run_id, v_next, p_event_kind, COALESCE(p_event_payload, '{}'::JSONB));
  RETURN TRUE;
END;
$$;

-- Search admission: budget reservation and run creation commit together.
-- The per-user advisory lock (migration 0017) serializes same-user creates,
-- so an idempotent replay never consumes budget twice and a rejected
-- request leaves no run row behind.
CREATE OR REPLACE FUNCTION public.create_search_run_with_budget(
  p_run_id UUID,
  p_user_id UUID,
  p_query TEXT,
  p_model TEXT,
  p_idempotency_key TEXT,
  p_request_hash TEXT,
  p_input_snapshot JSONB,
  p_daily_limit INTEGER,
  p_ttl_seconds INTEGER DEFAULT 3600
)
RETURNS SETOF public.research_runs
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_run public.research_runs%ROWTYPE;
  v_count INTEGER;
  v_day DATE := (now() AT TIME ZONE 'UTC')::DATE;
BEGIN
  IF p_user_id IS NOT NULL THEN
    PERFORM pg_catalog.pg_advisory_xact_lock(
      pg_catalog.hashtextextended(p_user_id::TEXT, 0)
    );
    IF EXISTS (
      SELECT 1
      FROM public.account_deletion_jobs j
      WHERE j.user_id = p_user_id
        AND j.status IN ('pending', 'processing', 'complete')
    ) THEN
      RAISE EXCEPTION USING
        ERRCODE = 'P0001',
        MESSAGE = 'account_deletion_in_progress';
    END IF;
  END IF;

  IF p_idempotency_key IS NOT NULL THEN
    SELECT * INTO v_run
    FROM public.research_runs
    WHERE user_id IS NOT DISTINCT FROM p_user_id
      AND idempotency_key = p_idempotency_key
      AND created_at >= now() - make_interval(secs => GREATEST(p_ttl_seconds, 1));
    IF FOUND THEN
      RETURN NEXT v_run;
      RETURN;
    END IF;
    UPDATE public.research_runs SET idempotency_key = NULL
    WHERE user_id IS NOT DISTINCT FROM p_user_id
      AND idempotency_key = p_idempotency_key
      AND created_at < now() - make_interval(secs => GREATEST(p_ttl_seconds, 1));
  END IF;

  INSERT INTO public.search_budget_counters (user_id, day, namespace, count, updated_at)
  VALUES (p_user_id, v_day, 'search', 1, now())
  ON CONFLICT (user_id, day, namespace)
  DO UPDATE SET count = public.search_budget_counters.count + 1, updated_at = now()
  RETURNING count INTO v_count;

  IF v_count > GREATEST(p_daily_limit, 0) THEN
    RAISE EXCEPTION USING
      ERRCODE = 'P0001',
      MESSAGE = 'search_budget_exceeded';
  END IF;

  INSERT INTO public.research_runs
    (id, user_id, query, model, results, idempotency_key, status, started,
     task, request_hash, input_snapshot)
  VALUES
    (p_run_id, p_user_id, p_query, p_model, '[]'::JSONB, p_idempotency_key,
     'pending', FALSE, 'search', p_request_hash, p_input_snapshot)
  RETURNING * INTO v_run;
  RETURN NEXT v_run;
END;
$$;

REVOKE ALL ON FUNCTION public.claim_research_run(UUID, TEXT, INTEGER) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.renew_run_lease(UUID, TEXT, INTEGER) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.release_run_lease(UUID, TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.append_run_event_guarded(UUID, TEXT, TEXT, JSONB) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.finalize_run_atomic(UUID, TEXT, TEXT, JSONB, TEXT, TEXT, JSONB) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.create_search_run_with_budget(UUID, UUID, TEXT, TEXT, TEXT, TEXT, JSONB, INTEGER, INTEGER) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.claim_research_run(UUID, TEXT, INTEGER) TO service_role;
GRANT EXECUTE ON FUNCTION public.renew_run_lease(UUID, TEXT, INTEGER) TO service_role;
GRANT EXECUTE ON FUNCTION public.release_run_lease(UUID, TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION public.append_run_event_guarded(UUID, TEXT, TEXT, JSONB) TO service_role;
GRANT EXECUTE ON FUNCTION public.finalize_run_atomic(UUID, TEXT, TEXT, JSONB, TEXT, TEXT, JSONB) TO service_role;
GRANT EXECUTE ON FUNCTION public.create_search_run_with_budget(UUID, UUID, TEXT, TEXT, TEXT, TEXT, JSONB, INTEGER, INTEGER) TO service_role;

COMMIT;
