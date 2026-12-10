"""Build immutable paper versions and evidence chunks (experiment-workspace §4/§6).

Sources are the already-permitted ones: paper abstracts (public metadata),
extracted project-PDF page text, and synthetic fixtures in evals. Hosted
web crawling stays fail-closed (see docs/STATUS.md blocker 9), so no
arbitrary URL content enters chunks. Rebuilding the same source revision
is a no-op: versions are immutable and only new revisions add chunks.
"""
import hashlib
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

ABSTRACT_EXTRACTION_VERSION = "abstract-sentences-v1"
PDF_EXTRACTION_VERSION = "pdf-page-sentences-v1"
PARSER_VERSION = "regex-sentence-split-v1"

_SENTENCE_PATTERN = re.compile(r"\S.*?(?:[.!?](?=\s|$)|$)", re.DOTALL)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sentence_spans(text: str) -> list[tuple[int, int, str]]:
    """Exact (start, end, sentence) spans covering `text` deterministically."""
    spans: list[tuple[int, int, str]] = []
    for match in _SENTENCE_PATTERN.finditer(text):
        sentence = match.group(0)
        if sentence.strip():
            spans.append((match.start(), match.end(), sentence))
    return spans


def _row(response: Any) -> dict[str, Any] | None:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    return None


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return [data]
    return [item for item in (data or []) if isinstance(item, dict)]


async def _find_version(
    supabase: Any, paper_id: str, source_revision: str, extraction_version: str
) -> dict[str, Any] | None:
    response = await (
        supabase.table("paper_versions")
        .select("*")
        .eq("paper_id", paper_id)
        .eq("source_revision", source_revision)
        .eq("extraction_version", extraction_version)
        .maybe_single()
        .execute()
    )
    return _row(response)


async def build_paper_version(
    supabase: Any, paper: dict[str, Any], *, source_type: str = "abstract"
) -> dict[str, Any] | None:
    """Create (or reuse) the abstract version + sentence chunks for a paper."""
    paper_id = str(paper.get("id") or "")
    abstract = paper.get("abstract")
    if not paper_id or not isinstance(abstract, str) or not abstract.strip():
        return None
    digest = content_hash(abstract)
    revision = f"abstract@{digest[:16]}"
    existing = await _find_version(
        supabase, paper_id, revision, ABSTRACT_EXTRACTION_VERSION
    )
    if existing is not None:
        return existing

    spans = sentence_spans(abstract)
    version_payload = {
        "paper_id": paper_id,
        "source_type": source_type,
        "source_revision": revision,
        "content_hash": digest,
        "extraction_version": ABSTRACT_EXTRACTION_VERSION,
        "parser_version": PARSER_VERSION,
        "license": paper.get("license"),
        "coverage": "abstract_only",
        "status": "ready" if spans else "failed",
    }
    try:
        created_response = await (
            supabase.table("paper_versions").insert(version_payload).execute()
        )
    except Exception:
        # Unique-violation race: another worker built this revision first.
        return await _find_version(
            supabase, paper_id, revision, ABSTRACT_EXTRACTION_VERSION
        )
    version = _row(created_response)
    if version is None or not version.get("id"):
        return await _find_version(
            supabase, paper_id, revision, ABSTRACT_EXTRACTION_VERSION
        )

    chunk_rows = [
        {
            "paper_version_id": version["id"],
            "chunk_index": index,
            "text": sentence,
            "locator": {
                "kind": "abstract_sentence",
                "start_offset": start,
                "end_offset": end,
                "section": None,
                "page": None,
            },
        }
        for index, (start, end, sentence) in enumerate(spans)
    ]
    if chunk_rows:
        await supabase.table("evidence_chunks").insert(chunk_rows).execute()
    return version


async def build_project_document_chunks(
    supabase: Any,
    *,
    project_id: str,
    document_id: str,
    pages: list[dict[str, Any]],
) -> int:
    """Chunk extracted PDF page text once per document; returns new chunk count."""
    existing = await (
        supabase.table("evidence_chunks")
        .select("id")
        .eq("project_document_id", document_id)
        .limit(1)
        .execute()
    )
    if _rows(existing):
        return 0

    chunk_rows: list[dict[str, Any]] = []
    for page in pages:
        page_number = page.get("page_number")
        text = page.get("text")
        if not isinstance(page_number, int) or not isinstance(text, str):
            continue
        for start, end, sentence in sentence_spans(text):
            chunk_rows.append(
                {
                    "project_document_id": document_id,
                    "project_document_page": page_number,
                    "project_id": project_id,
                    "chunk_index": len(chunk_rows),
                    "page_start": page_number,
                    "page_end": page_number,
                    "text": sentence,
                    "locator": {
                        "kind": "pdf_page_sentence",
                        "page": page_number,
                        "start_offset": start,
                        "end_offset": end,
                        "citation_id": f"{document_id}:page:{page_number}",
                    },
                }
            )
    if not chunk_rows:
        return 0
    await supabase.table("evidence_chunks").insert(chunk_rows).execute()
    return len(chunk_rows)


async def load_chunks_for_sources(
    supabase: Any,
    *,
    paper_ids: list[str],
    project_id: str | None = None,
) -> list[dict[str, Any]]:
    """Load chunks for resolved paper ids (and optionally project documents)."""
    chunks: list[dict[str, Any]] = []
    if paper_ids:
        versions_response = await (
            supabase.table("paper_versions")
            .select("id,paper_id,source_revision")
            .in_("paper_id", paper_ids)
            .execute()
        )
        versions = _rows(versions_response)
        version_by_id = {str(v["id"]): v for v in versions if v.get("id")}
        if version_by_id:
            chunks_response = await (
                supabase.table("evidence_chunks")
                .select("*")
                .in_("paper_version_id", list(version_by_id.keys()))
                .execute()
            )
            for chunk in _rows(chunks_response):
                version = version_by_id.get(str(chunk.get("paper_version_id") or ""))
                if version is not None:
                    chunk = {
                        **chunk,
                        "paper_id": version.get("paper_id"),
                        "source_revision": version.get("source_revision"),
                    }
                chunks.append(chunk)
    if project_id:
        documents_response = await (
            supabase.table("project_documents")
            .select("id,filename")
            .eq("project_id", project_id)
            .execute()
        )
        document_ids = [str(d["id"]) for d in _rows(documents_response) if d.get("id")]
        if document_ids:
            pages_response = await (
                supabase.table("project_document_pages")
                .select("*")
                .in_("document_id", document_ids)
                .execute()
            )
            pages_by_document: dict[str, list[dict[str, Any]]] = {}
            for page in _rows(pages_response):
                pages_by_document.setdefault(str(page.get("document_id")), []).append(page)
            for document_id in document_ids:
                await build_project_document_chunks(
                    supabase,
                    project_id=project_id,
                    document_id=document_id,
                    pages=pages_by_document.get(document_id, []),
                )
            chunks_response = await (
                supabase.table("evidence_chunks")
                .select("*")
                .eq("project_id", project_id)
                .execute()
            )
            chunks.extend(_rows(chunks_response))
    return chunks
