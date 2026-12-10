-- Rollback for migration 0037 (evidence comparison).
-- Preconditions: stop API writers/decisions first. Drops versions, chunks,
-- claims, evidence links and reviews created since 0037; project PDFs,
-- papers, questions and runs are untouched.

BEGIN;

DROP FUNCTION IF EXISTS public.match_evidence_chunks(public.vector(1536), TEXT[], UUID, INTEGER);
DROP FUNCTION IF EXISTS public.search_evidence_chunks(TEXT, TEXT[], UUID, INTEGER);
DROP TABLE IF EXISTS public.claim_reviews;
DROP TABLE IF EXISTS public.claim_evidence;
DROP TABLE IF EXISTS public.claims;
DROP TABLE IF EXISTS public.extraction_cache;
DROP TABLE IF EXISTS public.evidence_chunks;
DROP TABLE IF EXISTS public.paper_versions;

COMMIT;
