-- Migration 0037: versioned paper evidence, chunks, claims and reviews.
-- Additive (experiment-workspace §4/§6). Papers gain immutable versions and
-- evidence chunks (abstract sentences, project-PDF pages); factual claims
-- link to exact chunk excerpts with review history. Authenticated access is
-- read-only through RLS; writes go through the API (service role) after
-- server-side project authorization, mirroring migrations 0031/0033.
-- Rollback: supabase/rollbacks/0037_evidence_comparison.sql

BEGIN;

CREATE TABLE IF NOT EXISTS public.paper_versions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paper_id TEXT NOT NULL REFERENCES public.papers(id) ON DELETE CASCADE,
  source_type TEXT NOT NULL CHECK (source_type IN (
    'abstract', 'project_pdf', 'public_arxiv_pdf', 'synthetic_fixture'
  )),
  source_revision TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  extraction_version TEXT NOT NULL,
  parser_version TEXT NOT NULL,
  license TEXT,
  coverage TEXT NOT NULL DEFAULT 'abstract_only'
    CHECK (coverage IN ('abstract_only', 'full_text', 'partial')),
  status TEXT NOT NULL DEFAULT 'ready'
    CHECK (status IN ('ready', 'failed', 'abstract_only')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (paper_id, source_revision, extraction_version)
);

CREATE TABLE IF NOT EXISTS public.evidence_chunks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paper_version_id UUID REFERENCES public.paper_versions(id) ON DELETE CASCADE,
  project_document_id UUID REFERENCES public.project_documents(id) ON DELETE CASCADE,
  project_document_page INTEGER,
  project_id UUID REFERENCES public.projects(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL,
  section TEXT,
  page_start INTEGER,
  page_end INTEGER,
  text TEXT NOT NULL CHECK (char_length(text) BETWEEN 1 AND 20000),
  locator JSONB NOT NULL DEFAULT '{}'::JSONB,
  embedding_model TEXT,
  embedding_version TEXT,
  embedding public.vector(1536),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (
    (paper_version_id IS NOT NULL AND project_id IS NULL)
    OR (paper_version_id IS NULL AND project_document_id IS NOT NULL AND project_id IS NOT NULL)
  )
);

-- Full-text search index over chunk text (generated, always in sync).
ALTER TABLE public.evidence_chunks
  ADD COLUMN IF NOT EXISTS search_tsv TSVECTOR
  GENERATED ALWAYS AS (to_tsvector('english', text)) STORED;

CREATE INDEX IF NOT EXISTS idx_evidence_chunks_paper_version
  ON public.evidence_chunks (paper_version_id, chunk_index);
CREATE INDEX IF NOT EXISTS idx_evidence_chunks_project
  ON public.evidence_chunks (project_id, chunk_index);
CREATE INDEX IF NOT EXISTS idx_evidence_chunks_search
  ON public.evidence_chunks USING GIN (search_tsv);
CREATE INDEX IF NOT EXISTS idx_evidence_chunks_embedding
  ON public.evidence_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

CREATE TABLE IF NOT EXISTS public.extraction_cache (
  cache_key TEXT PRIMARY KEY,
  claim_payload JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.claims (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id UUID REFERENCES public.research_questions(id) ON DELETE CASCADE,
  project_id UUID REFERENCES public.projects(id) ON DELETE CASCADE,
  run_id UUID REFERENCES public.research_runs(id) ON DELETE SET NULL,
  claim_text TEXT NOT NULL CHECK (char_length(claim_text) BETWEEN 1 AND 2000),
  condition JSONB NOT NULL DEFAULT '{}'::JSONB,
  value_numeric NUMERIC,
  unit TEXT,
  provenance TEXT NOT NULL DEFAULT 'extractive' CHECK (provenance IN (
    'paper_reported', 'model_suggestion', 'user_measured',
    'independently_reviewed', 'extractive'
  )),
  extraction_cache_key TEXT,
  status TEXT NOT NULL DEFAULT 'supported'
    CHECK (status IN ('supported', 'unsupported', 'ambiguous', 'corrected')),
  created_by UUID REFERENCES auth.users(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (question_id IS NOT NULL OR project_id IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_claims_question
  ON public.claims (question_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_claims_project
  ON public.claims (project_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.claim_evidence (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  claim_id UUID NOT NULL REFERENCES public.claims(id) ON DELETE CASCADE,
  chunk_id UUID NOT NULL REFERENCES public.evidence_chunks(id) ON DELETE CASCADE,
  paper_version_id UUID REFERENCES public.paper_versions(id) ON DELETE CASCADE,
  excerpt TEXT NOT NULL CHECK (char_length(excerpt) BETWEEN 1 AND 20000),
  excerpt_hash TEXT NOT NULL,
  locator JSONB NOT NULL DEFAULT '{}'::JSONB,
  relation TEXT NOT NULL DEFAULT 'supports' CHECK (relation IN (
    'supports', 'contradicts', 'mentions', 'not_verified'
  )),
  verified BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (claim_id, chunk_id, excerpt_hash)
);

CREATE TABLE IF NOT EXISTS public.claim_reviews (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  claim_id UUID NOT NULL REFERENCES public.claims(id) ON DELETE CASCADE,
  author_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  action TEXT NOT NULL CHECK (action IN ('confirm', 'correct', 'dispute')),
  note TEXT CHECK (note IS NULL OR char_length(note) <= 2000),
  original_value JSONB,
  corrected_value JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_claim_reviews_claim
  ON public.claim_reviews (claim_id, created_at DESC);

-- Chunk search RPCs. Callers (API services) resolve and pass the eligible
-- source/project scope first; these functions never widen it.
CREATE OR REPLACE FUNCTION public.search_evidence_chunks(
  p_query TEXT,
  p_paper_ids TEXT[] DEFAULT NULL,
  p_project_id UUID DEFAULT NULL,
  p_limit INTEGER DEFAULT 20
)
RETURNS TABLE(
  chunk_id UUID, paper_version_id UUID, paper_id TEXT, project_document_id UUID,
  project_id UUID, chunk_index INTEGER, section TEXT, page_start INTEGER,
  page_end INTEGER, text TEXT, locator JSONB, score REAL
)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
  SELECT
    c.id, c.paper_version_id, pv.paper_id, c.project_document_id,
    c.project_id, c.chunk_index, c.section, c.page_start, c.page_end,
    c.text, c.locator,
    ts_rank(c.search_tsv, websearch_to_tsquery('english', p_query))::REAL AS score
  FROM public.evidence_chunks c
  LEFT JOIN public.paper_versions pv ON pv.id = c.paper_version_id
  WHERE c.search_tsv @@ websearch_to_tsquery('english', p_query)
    AND (
      (p_paper_ids IS NOT NULL AND pv.paper_id = ANY (p_paper_ids))
      OR (p_project_id IS NOT NULL AND c.project_id = p_project_id)
    )
  ORDER BY score DESC
  LIMIT GREATEST(COALESCE(p_limit, 20), 1)
$$;

CREATE OR REPLACE FUNCTION public.match_evidence_chunks(
  p_embedding public.vector(1536),
  p_paper_ids TEXT[] DEFAULT NULL,
  p_project_id UUID DEFAULT NULL,
  p_limit INTEGER DEFAULT 20
)
RETURNS TABLE(
  chunk_id UUID, paper_version_id UUID, paper_id TEXT, project_document_id UUID,
  project_id UUID, chunk_index INTEGER, section TEXT, page_start INTEGER,
  page_end INTEGER, text TEXT, locator JSONB, score REAL
)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
  SELECT
    c.id, c.paper_version_id, pv.paper_id, c.project_document_id,
    c.project_id, c.chunk_index, c.section, c.page_start, c.page_end,
    c.text, c.locator,
    (1 - (c.embedding <=> p_embedding))::REAL AS score
  FROM public.evidence_chunks c
  LEFT JOIN public.paper_versions pv ON pv.id = c.paper_version_id
  WHERE c.embedding IS NOT NULL
    AND (
      (p_paper_ids IS NOT NULL AND pv.paper_id = ANY (p_paper_ids))
      OR (p_project_id IS NOT NULL AND c.project_id = p_project_id)
    )
  ORDER BY c.embedding <=> p_embedding
  LIMIT GREATEST(COALESCE(p_limit, 20), 1)
$$;

-- RLS: public paper versions/chunks are world-readable to authenticated
-- users (papers already are); project chunks/claims follow project access.
ALTER TABLE public.paper_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evidence_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extraction_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.claims ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.claim_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.claim_reviews ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS paper_versions_authenticated_read ON public.paper_versions;
CREATE POLICY paper_versions_authenticated_read ON public.paper_versions
  FOR SELECT TO authenticated USING (true);

DROP POLICY IF EXISTS evidence_chunks_read ON public.evidence_chunks;
CREATE POLICY evidence_chunks_read ON public.evidence_chunks
  FOR SELECT TO authenticated USING (
    paper_version_id IS NOT NULL
    OR (project_id IS NOT NULL AND public.can_access_project(project_id))
  );

DROP POLICY IF EXISTS claims_read ON public.claims;
CREATE POLICY claims_read ON public.claims
  FOR SELECT TO authenticated USING (
    (project_id IS NOT NULL AND public.can_access_project(project_id))
    OR (question_id IS NOT NULL AND EXISTS (
      SELECT 1 FROM public.research_questions q
      WHERE q.id = question_id AND public.can_access_project(q.project_id)
    ))
  );

DROP POLICY IF EXISTS claim_evidence_read ON public.claim_evidence;
CREATE POLICY claim_evidence_read ON public.claim_evidence
  FOR SELECT TO authenticated USING (EXISTS (
    SELECT 1 FROM public.claims cl
    WHERE cl.id = claim_id
      AND (
        (cl.project_id IS NOT NULL AND public.can_access_project(cl.project_id))
        OR (cl.question_id IS NOT NULL AND EXISTS (
          SELECT 1 FROM public.research_questions q
          WHERE q.id = cl.question_id AND public.can_access_project(q.project_id)
        ))
      )
  ));

DROP POLICY IF EXISTS claim_reviews_read ON public.claim_reviews;
CREATE POLICY claim_reviews_read ON public.claim_reviews
  FOR SELECT TO authenticated USING (EXISTS (
    SELECT 1 FROM public.claims cl
    WHERE cl.id = claim_id
      AND (
        (cl.project_id IS NOT NULL AND public.can_access_project(cl.project_id))
        OR (cl.question_id IS NOT NULL AND EXISTS (
          SELECT 1 FROM public.research_questions q
          WHERE q.id = cl.question_id AND public.can_access_project(q.project_id)
        ))
      )
  ));

-- extraction_cache intentionally has no authenticated policies (service-only).
REVOKE ALL ON public.paper_versions, public.evidence_chunks, public.extraction_cache,
  public.claims, public.claim_evidence, public.claim_reviews FROM PUBLIC, anon;
REVOKE INSERT, UPDATE, DELETE ON public.paper_versions, public.evidence_chunks,
  public.claims, public.claim_evidence, public.claim_reviews FROM authenticated;
GRANT SELECT ON public.paper_versions, public.evidence_chunks, public.claims,
  public.claim_evidence, public.claim_reviews TO authenticated;

REVOKE ALL ON FUNCTION public.search_evidence_chunks(TEXT, TEXT[], UUID, INTEGER) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.match_evidence_chunks(public.vector(1536), TEXT[], UUID, INTEGER) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.search_evidence_chunks(TEXT, TEXT[], UUID, INTEGER) TO service_role;
GRANT EXECUTE ON FUNCTION public.match_evidence_chunks(public.vector(1536), TEXT[], UUID, INTEGER) TO service_role;

COMMIT;
