"""An approved correction becomes a chunk, in the same collection, ranked first.

Same store, same subject filter, kind=correction. Not a second vector store: two stores
would mean two queries, two thresholds and a merge step with its own opinions, and the
retriever's subject filter would stop being the one gate everything passes through.

The chunk id is derived from the correction's row id, so approving the same correction
again -- or editing and re-approving it -- updates the same chunk rather than leaving
the old wording in the store next to the new.
"""
from __future__ import annotations

from ..config import Settings, get_settings
from ..index.chunker import SEARCH_TOKEN_LIMIT, content_hash, trim_to_tokens
from ..index.store import Store
from ..models import Chunk, ChunkKind

PREFIX = "correction"

def chunk_id(correction_id: int) -> str:
    return f"{PREFIX}:{correction_id}"

def correction_chunk(correction, count=None) -> Chunk:
    """The chunk an approved correction becomes."""
    from ..index.chunker import _approx_tokens
    count = count or _approx_tokens
    text = (f"An approved correction for {correction.subject}.\n"
            f"Question: {correction.question}\n"
            f"The correct answer: {correction.text}")
    metadata = Chunk.clean_metadata({
        "paper_id": chunk_id(correction.id),
        "part_id": str(correction.id),
        "citation": f"approved correction #{correction.id}",
        "subject": correction.subject,
        "kind": ChunkKind.CORRECTION,
        "synthetic": False,
        "has_mark_scheme": False,
        "correction_id": correction.id,
    })
    metadata["content_hash"] = content_hash(text, metadata)
    search = trim_to_tokens(f"{correction.question} {correction.text}",
                            SEARCH_TOKEN_LIMIT, count)
    return Chunk(id=chunk_id(correction.id), text=text, search_text=search, metadata=metadata)

def publish_correction(correction, store: Store, embed, repo=None, count=None) -> str:
    """Put an approved correction into the store and record where it went.

    Only approved ones. A pending correction is someone's opinion until a human says
    otherwise, and with BIOBOT_AUTO_APPROVE=false that human has not said it yet.
    """
    if correction.status != "approved":
        raise ValueError(f"correction {correction.id} is {correction.status}, not approved")
    chunk = correction_chunk(correction, count)
    store.collection.upsert(
        ids=[chunk.id], documents=[chunk.text], metadatas=[dict(chunk.metadata)],
        embeddings=embed([chunk.search_text]))
    if repo is not None:
        repo.set_correction_chunk(correction.id, chunk.id)
    return chunk.id

def republish_all(repo, store: Store, embed, settings: Settings | None = None) -> int:
    """Put every approved correction back in the store. Used after `ingest --reset`,
    which drops the collection and with it the corrections that lived in it."""
    settings = settings or get_settings()
    published = 0
    for correction in repo.list_corrections(status="approved"):
        publish_correction(correction, store, embed, repo)
        published += 1
    return published
