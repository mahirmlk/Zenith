-- Rollback for migration 0035 (research questions).
-- Precondition: export or accept loss of research_questions rows. Decisions
-- and experiment records added by later migrations do not live here, but
-- stopping the API writers first (deploy without questions routes) is still
-- required. This rollback is intentionally destructive to this table only.

BEGIN;

DROP TABLE IF EXISTS public.research_questions;

COMMIT;
