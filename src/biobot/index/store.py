"""The Chroma collection. One collection, pinned to one embedding model.

Three guarantees, each one a thing that went wrong before it existed:

Re-ingest is idempotent. Chunk ids are the paper id plus the part id, so a second run
over the same PDF updates the same rows. Nothing ever inserts a second copy.

A parser fix leaves no stale chunks. sync_paper is told every chunk a paper now has, so
ids that disappeared are deleted and only changed hashes are re-embedded. Re-indexing a
paper after a fix used to leave the parts the old parser had invented sitting in the
store, still retrievable.

The collection refuses to mix models. Vectors from two embedding models live in
unrelated spaces, and comparing them returns confident nonsense rather than an error, so
the model's name is written into the collection when it is created and checked on every
open. Changing EMBED_MODEL means `biobot ingest --reset`, explicitly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..models import Chunk, Scalar

_MODEL_KEY = "embed_model"
_SPACE_KEY = "hnsw:space"
_UPSERT_BATCH = 256

class ModelMismatchError(RuntimeError):
    """The collection was built by a different embedding model."""

@dataclass
class SyncResult:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    deleted: int = 0

    def merge(self, other: SyncResult) -> SyncResult:
        return SyncResult(self.added + other.added, self.updated + other.updated,
                          self.skipped + other.skipped, self.deleted + other.deleted)

    def __str__(self) -> str:
        return (f"{self.added} added, {self.updated} updated, "
                f"{self.skipped} unchanged, {self.deleted} removed")

@dataclass
class Hit:
    id: str
    text: str
    metadata: dict[str, Scalar]
    similarity: float                 # 1 - cosine distance, because the vectors are unit length
    embedding: list[float] = field(default_factory=list)

class Store:
    def __init__(self, path: Path, collection: str, embed_model: str) -> None:
        self.path = path
        self.collection_name = collection
        self.embed_model = embed_model
        self._client = None
        self._collection = None

    # ------------------------------------------------------------------ open
    @property
    def collection(self):
        if self._collection is None:
            import chromadb
            self.path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self.path))
            self._collection = self._open()
        return self._collection

    def _open(self):
        existing = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={_MODEL_KEY: self.embed_model, _SPACE_KEY: "cosine"})
        pinned = (existing.metadata or {}).get(_MODEL_KEY)
        if pinned and pinned != self.embed_model:
            raise ModelMismatchError(
                f"the collection {self.collection_name!r} in {self.path} was built with "
                f"{pinned!r}, and EMBED_MODEL is now {self.embed_model!r}. Vectors from two "
                "models are not comparable, and comparing them returns confident nonsense "
                "rather than an error. Run `biobot ingest --reset` to rebuild it.")
        return existing

    def reset(self) -> None:
        """Drop the collection. Only `biobot ingest --reset` calls this."""
        import chromadb
        self.path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.path))
        try:
            self._client.delete_collection(self.collection_name)
        except Exception:
            pass                                   # it was not there: that is the end state
        self._collection = None

    def count(self) -> int:
        return int(self.collection.count())

    # ----------------------------------------------------------------- write
    def hashes_for(self, paper_id: str) -> dict[str, str]:
        """Every chunk this paper has in the store now, and its content hash."""
        got = self.collection.get(where={"paper_id": paper_id}, include=["metadatas"])
        return {cid: (meta or {}).get("content_hash", "")
                for cid, meta in zip(got.get("ids", []), got.get("metadatas", []))}

    def sync_paper(self, paper_id: str, chunks: list[Chunk], embed) -> SyncResult:
        """Make the store match `chunks` for this paper, and nothing else.

        `embed` takes the search texts of the chunks that actually changed, so an ingest
        that found nothing new costs no embedding at all.
        """
        before = self.hashes_for(paper_id)
        result = SyncResult()
        changed: list[Chunk] = []
        for chunk in chunks:
            old = before.get(chunk.id)
            if old is None:
                result.added += 1
                changed.append(chunk)
            elif old != chunk.metadata.get("content_hash"):
                result.updated += 1
                changed.append(chunk)
            else:
                result.skipped += 1
        gone = sorted(set(before) - {c.id for c in chunks})
        if gone:
            self.collection.delete(ids=gone)
            result.deleted = len(gone)
        if changed:
            vectors = embed([c.search_text for c in changed])
            self._upsert(changed, vectors)
        return result

    def add_chunks(self, chunks: list[Chunk], embed) -> SyncResult:
        """Put chunks in without touching anything else. Corrections arrive this way:
        they belong to no paper, so there is nothing of theirs to sync against."""
        if not chunks:
            return SyncResult()
        self._upsert(chunks, embed([c.search_text for c in chunks]))
        return SyncResult(added=len(chunks))

    def _upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        for i in range(0, len(chunks), _UPSERT_BATCH):
            batch = chunks[i:i + _UPSERT_BATCH]
            self.collection.upsert(
                ids=[c.id for c in batch],
                documents=[c.text for c in batch],
                metadatas=[dict(c.metadata) for c in batch],
                embeddings=vectors[i:i + _UPSERT_BATCH])

    def delete_paper(self, paper_id: str) -> int:
        ids = list(self.hashes_for(paper_id))
        if ids:
            self.collection.delete(ids=ids)
        return len(ids)

    def paper_ids(self) -> set[str]:
        got = self.collection.get(include=["metadatas"])
        return {(m or {}).get("paper_id", "") for m in got.get("metadatas", [])} - {""}

    # ------------------------------------------------------------------ read
    def query(self, vector: list[float], n: int, where: dict[str, Any] | None = None,
              with_embeddings: bool = False) -> list[Hit]:
        include = ["documents", "metadatas", "distances"]
        if with_embeddings:
            include.append("embeddings")
        got = self.collection.query(query_embeddings=[vector], n_results=max(1, n),
                                    where=where or None, include=include)
        hits: list[Hit] = []
        embeddings = got.get("embeddings") or [[]]
        for i, cid in enumerate(got.get("ids", [[]])[0]):
            hits.append(Hit(
                id=cid,
                text=got["documents"][0][i],
                metadata=got["metadatas"][0][i] or {},
                # Cosine distance on unit vectors: similarity is 1 - distance, full stop.
                similarity=1.0 - float(got["distances"][0][i]),
                embedding=list(embeddings[0][i]) if with_embeddings and embeddings[0] is not None else []))
        return hits

    def get(self, chunk_id: str) -> Hit | None:
        got = self.collection.get(ids=[chunk_id], include=["documents", "metadatas"])
        if not got.get("ids"):
            return None
        return Hit(id=got["ids"][0], text=got["documents"][0],
                   metadata=got["metadatas"][0] or {}, similarity=1.0)

def get_store(settings=None) -> Store:
    from ..config import get_settings
    settings = settings or get_settings()
    return Store(settings.db_dir, settings.collection, settings.embed_model)
