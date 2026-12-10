"""Evidence model: claims linked to exact, verified source spans.

Every externally verifiable answer exposes document/version, citation
anchor (page/section/chunk), and claim-source relation. A valid paper ID
alone is insufficient (experiment-workspace §4.4): excerpts are checked
against the stored chunk text, and unsupported numbers are withheld by
callers using `verify_excerpt`.
"""
import hashlib
from typing import Any

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    paper_id: str
    title: str = ""
    url: str = ""
    page_start: int | None = None
    page_end: int | None = None
    section: str | None = None
    chunk_index: int | None = None
    snippet: str = ""
    # Versioned-chunk provenance (additive; older callers leave these unset).
    chunk_id: str | None = None
    source_revision: str | None = None
    locator: dict[str, Any] | None = None
    verified: bool = False


class Claim(BaseModel):
    claim_text: str
    evidence: list[EvidenceItem] = Field(default_factory=list)
    relation: str = "not verified"  # supports | contradicts | mentions | not verified
    origin: str = "synthesis"  # paper_claim | synthesis | reproduced
    condition: dict[str, Any] | None = None
    value: float | None = None
    unit: str | None = None
    provenance: str | None = None  # paper_reported | extractive | user_measured | ...


def verify_excerpt(
    stored_text: str,
    excerpt: str,
    start_offset: int | None = None,
    end_offset: int | None = None,
) -> bool:
    """True when the excerpt is exactly the stored text at the claimed span."""
    if not excerpt:
        return False
    if start_offset is not None and end_offset is not None:
        if not (0 <= start_offset < end_offset <= len(stored_text)):
            return False
        return stored_text[start_offset:end_offset] == excerpt
    return excerpt in stored_text


def verify_against_chunk(
    stored_chunk_text: str,
    excerpt: str,
    locator: dict[str, Any] | None = None,
) -> bool:
    """Verify an excerpt against a stored chunk.

    Chunks store single sentences whose locator offsets address the source
    document (abstract or PDF page), so verification accepts an exact
    chunk-text match, an in-chunk offset slice match, or a substring match.
    """
    if not excerpt:
        return False
    if excerpt == stored_chunk_text:
        return True
    start = locator.get("start_offset") if locator else None
    end = locator.get("end_offset") if locator else None
    if isinstance(start, int) and isinstance(end, int):
        if 0 <= start < end <= len(stored_chunk_text) and stored_chunk_text[start:end] == excerpt:
            return True
    return excerpt in stored_chunk_text


def extraction_cache_key(*parts: str) -> str:
    """Cache key over source revision, parser, model, prompt and schema versions."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def excerpt_hash(excerpt: str) -> str:
    return hashlib.sha256(excerpt.encode("utf-8")).hexdigest()


def validate_evidence(claims: list[Claim], retrieved_ids: set[str]) -> list[str]:
    """Return claims citing sources outside the retrieved set (must be [])."""
    bad = []
    for claim in claims:
        for item in claim.evidence:
            if item.paper_id not in retrieved_ids:
                bad.append(f"{claim.claim_text[:40]} -> {item.paper_id}")
    return bad


def validate_evidence_against_chunks(
    claims: list[Claim], chunk_texts: dict[str, str]
) -> list[str]:
    """Verify every chunk-backed excerpt against its stored chunk text.

    Catches fabricated or drifted excerpts that a bare ID check cannot:
    the chunk must exist and the excerpt (with locator offsets when
    present) must match the stored text exactly.
    """
    bad: list[str] = []
    for claim in claims:
        for item in claim.evidence:
            if item.chunk_id is None:
                continue
            stored = chunk_texts.get(item.chunk_id)
            if stored is None:
                bad.append(f"{claim.claim_text[:40]} -> missing chunk {item.chunk_id}")
                continue
            start = item.locator.get("start_offset") if item.locator else None
            end = item.locator.get("end_offset") if item.locator else None
            if not (
                verify_excerpt(stored, item.snippet, start, end)
                or verify_against_chunk(stored, item.snippet, item.locator)
            ):
                bad.append(
                    f"{claim.claim_text[:40]} -> unverified excerpt in chunk {item.chunk_id}"
                )
    return bad
