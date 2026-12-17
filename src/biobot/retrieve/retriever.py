"""The corrective gate. Retrieve, then grade, and only then may the tutor speak.

Five steps, in this order, every time:

    1  embed the question with the same model that built the store
    2  filter to the chosen subject -- a filter on the query, not a sentence in the prompt
    3  put approved corrections first, because a fix someone made outranks a paper
    4  fetch about three times the wanted set, then MMR at lambda 0.7, keep four
    5  label the set strong / weak / not covered, and return the grade with the chunks

Why MMR and not plain top-k. Sibling parts share one long stem, so they embed almost
identically: of 38 near-duplicate pairs measured, 36 were siblings of the same question,
and plain top-4 spent three of its four slots on one question. MMR scores each next pick
as lambda * similarity to the question - (1 - lambda) * similarity to what is already
picked. At lambda 0.7 and k=4 the target question was found 20 times out of 20 with 3.4
distinct questions in the set; at 0.5 the novelty term starts displacing the right answer.

Why a band and not a cutoff. In-scope questions scored 0.37 to 0.90 and out-of-scope
0.11 to 0.40 -- the ranges overlap, so no single number separates them. The band is a
judgement the model is told about, not a claim that the sources are right. And NONE
sends no chunks at all: an unrelated past paper in the prompt is an invitation to treat
it as evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..config import Settings, get_settings
from ..index.store import Hit, Store
from ..models import ChunkKind, Coverage, Subject

# How many candidates to fetch per wanted chunk before MMR picks between them.
_OVERFETCH = 3

@dataclass
class Retrieval:
    """What the gate returns. The grade travels with the chunks, never apart from them."""
    coverage: Coverage
    hits: list[Hit] = field(default_factory=list)
    top_similarity: float = 0.0
    subject: Subject | None = None
    considered: int = 0                    # how many candidates MMR chose between

    @property
    def used_correction(self) -> bool:
        return any(h.metadata.get("kind") == ChunkKind.CORRECTION.value for h in self.hits)

    @property
    def citations(self) -> list[str]:
        return [str(h.metadata.get("citation", h.id)) for h in self.hits]

def _dot(a: list[float], b: list[float]) -> float:
    """Cosine similarity: the vectors are unit length, so the dot product is all it takes."""
    return sum(x * y for x, y in zip(a, b))

def mmr(query: list[float], candidates: list[Hit], k: int, lambda_: float,
        already: list[Hit] | None = None) -> list[Hit]:
    """Maximal marginal relevance. Relevant to the question, and different from what is
    already in the set."""
    picked: list[Hit] = list(already or [])
    pool = [c for c in candidates if c.id not in {p.id for p in picked}]
    out: list[Hit] = []
    while pool and len(out) + len(picked) < k:
        best, best_score = None, None
        for candidate in pool:
            novelty = max((_dot(candidate.embedding, p.embedding)
                           for p in picked + out if p.embedding and candidate.embedding),
                          default=0.0)
            score = lambda_ * candidate.similarity - (1 - lambda_) * novelty
            if best_score is None or score > best_score:
                best, best_score = candidate, score
        out.append(best)
        pool.remove(best)
    return out

def grade(top_similarity: float, settings: Settings) -> Coverage:
    """Strong, weak, or not covered. A setting, not a vibe."""
    if top_similarity >= settings.sim_strong:
        return Coverage.STRONG
    if top_similarity >= settings.sim_weak:
        return Coverage.WEAK
    return Coverage.NONE

class Retriever:
    def __init__(self, store: Store, embedder, settings: Settings | None = None) -> None:
        self.store = store
        self.embedder = embedder
        self.settings = settings or get_settings()

    def retrieve(self, question: str, subject: Subject, k: int | None = None) -> Retrieval:
        settings = self.settings
        k = k or settings.top_k
        if self.embedder.model_name != self.store.embed_model:
            # Two models' vectors are not comparable, and the comparison does not fail --
            # it returns a confident number. That has to be an error, here, before it is used.
            raise RuntimeError(
                f"the store was built with {self.store.embed_model!r} but the question would "
                f"be embedded with {self.embedder.model_name!r}. Run `biobot ingest --reset`.")

        vector = self.embedder.embed_query(question)
        # The subject is a filter on the query. Never a sentence added to the prompt, and
        # never optional: a chemistry answer built from biology papers is not a near miss.
        where = {"subject": subject.value}
        candidates = self.store.query(vector, k * _OVERFETCH, where=where, with_embeddings=True)
        corrections = self.store.query(
            vector, k, where={"$and": [where, {"kind": ChunkKind.CORRECTION.value}]},
            with_embeddings=True)

        pool: dict[str, Hit] = {h.id: h for h in candidates}
        pool.update({h.id: h for h in corrections})
        if not pool:
            return Retrieval(Coverage.NONE, [], 0.0, subject, 0)

        top = max(h.similarity for h in pool.values())
        coverage = grade(top, settings)
        if coverage is Coverage.NONE:
            # Nothing passed the floor. Send no chunks: unrelated sources in a prompt are
            # an invitation to treat them as evidence.
            return Retrieval(coverage, [], top, subject, len(pool))

        # Corrections lead -- but a correction has to clear the floor to be used at all,
        # by whichever route it arrived. The model is told a correction was written by a
        # teacher, so an off-topic one carries more weight than an off-topic past paper
        # would, and MMR picking it for variety is not the same as the retriever finding
        # it relevant.
        pool = {cid: hit for cid, hit in pool.items()
                if hit.metadata.get("kind") != ChunkKind.CORRECTION.value
                or hit.similarity >= settings.sim_weak}
        leading = [h for h in corrections if h.similarity >= settings.sim_weak][:max(0, k - 1)]
        rest = [h for h in pool.values() if h.id not in {c.id for c in leading}]
        chosen = leading + mmr(vector, rest, k, settings.mmr_lambda, already=leading)
        return Retrieval(coverage, chosen[:k], top, subject, len(pool))

def get_retriever(settings: Settings | None = None) -> Retriever:
    from ..index.embed import get_embedder
    from ..index.store import get_store
    settings = settings or get_settings()
    return Retriever(get_store(settings), get_embedder(settings.embed_model), settings)
