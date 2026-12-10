-- Rollback for migration 0039 (watch matches).
-- Preconditions: stop ingestion/API writers first. Drops match review
-- state recorded since 0039; watchlists and notifications are untouched.

BEGIN;

DROP TABLE IF EXISTS public.watch_matches;

COMMIT;
