"""The embedding model, and the only place a search text is ever cut.

Two rules, both of them load-bearing:

Vectors are normalised. Chroma's cosine distance and the similarity the grader reads are
only the same number -- similarity = 1 - distance -- while that holds. A rewrite once
used 1 - distance/2, the squared-L2 formula, which inflated every score: an off-topic
question at a true 0.24 scored 0.62 and read as 'strong', so 'the papers do not cover
that' could never fire.

Nothing is truncated quietly. MiniLM ignores whatever runs past its 256 word-pieces
without saying so, so a text that is too long is refused here rather than silently cut
in a second place -- chunker.py has already trimmed it, and if it did not, that is a bug
worth seeing rather than a vector worth trusting.

The model is loaded on first use, so `biobot --help` does not pay for torch.
"""
from __future__ import annotations

from functools import lru_cache

from ..config import Settings, get_settings

# What MiniLM actually reads, special tokens included.
MODEL_TOKEN_LIMIT = 256
_BATCH = 64

class TooLongForModel(ValueError):
    """A text longer than the model reads. Truncating here would hide the loss."""

class Embedder:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return self._model

    @property
    def dimensions(self) -> int:
        return int(self.model.get_sentence_embedding_dimension())

    def count_tokens(self, text: str) -> int:
        """Word-pieces, as the model itself counts them."""
        return len(self.model.tokenizer(text)["input_ids"])

    def check(self, texts: list[str]) -> None:
        for text in texts:
            n = self.count_tokens(text)
            if n > MODEL_TOKEN_LIMIT:
                raise TooLongForModel(
                    f"{n} tokens is past {self.model_name}'s {MODEL_TOKEN_LIMIT}-token input. "
                    "The chunker should have trimmed this; refusing rather than embedding "
                    f"a text the model would read only the first part of: {text[:80]!r}...")

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Normalised vectors, in batches."""
        if not texts:
            return []
        self.check(texts)
        out = self.model.encode(texts, batch_size=_BATCH, normalize_embeddings=True,
                                show_progress_bar=False, convert_to_numpy=True)
        return [vector.tolist() for vector in out]

    def embed_query(self, text: str) -> list[float]:
        """A question. Trimmed rather than refused: a student's long question is not a bug,
        and the front of a question is the part that says what it asks."""
        from ..index.chunker import trim_to_tokens
        return self.embed([trim_to_tokens(text, MODEL_TOKEN_LIMIT - 4, self.count_tokens)])[0]

@lru_cache(maxsize=2)
def get_embedder(model_name: str | None = None) -> Embedder:
    """Cached: the API loads the model once at startup, not once per request."""
    settings: Settings = get_settings()
    return Embedder(model_name or settings.embed_model)

def count_tokens(text: str) -> int:
    return get_embedder().count_tokens(text)
