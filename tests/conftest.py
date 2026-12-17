"""Shared test fixtures.

Nothing here downloads a model, opens a network connection or needs Ollama. The real
embedder and the real LLM are replaced by fakes that are deterministic, so a test that
fails has found a bug rather than a different random draw -- and the whole suite stays
fast enough to run on every edit.

The synthetic papers are the other half: the parsers are checked against the ground
truth that was recorded while those PDFs were laid out, so "it parsed" means "it parsed
into exactly the questions, parts and marks that are on the page".
"""
import hashlib
import json
import math
import os
from pathlib import Path

import pytest

from biobot import config

_ENV = ("OLLAMA_MODEL", "OLLAMA_HOST", "OLLAMA_NUM_CTX", "EMBED_MODEL", "INCLUDE_SYNTHETIC")

SYNTHETIC = config.ROOT / "data" / "synthetic"
SETS = ("doubt_bank", "full_papers")

# --------------------------------------------------------------------- settings

@pytest.fixture
def make_settings(tmp_path, monkeypatch):
    """Build Settings whose folders all live under tmp_path, ignoring the real .env and shell variables.
    Pass env overrides as keywords: make_settings(INCLUDE_SYNTHETIC="true")."""
    for name in list(os.environ):
        if name.startswith("BIOBOT_") or name in _ENV:
            monkeypatch.delenv(name)
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)

    def build(**env: str) -> config.Settings:
        monkeypatch.setenv("BIOBOT_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("BIOBOT_DB_DIR", str(tmp_path / "vector_db"))
        monkeypatch.setenv("BIOBOT_VAR_DIR", str(tmp_path / "var"))
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        config.get_settings.cache_clear()
        return config.get_settings()

    yield build
    config.get_settings.cache_clear()

# ------------------------------------------------------------- synthetic papers

def ground_truth_files(paper_type: str | None = None) -> list[Path]:
    """Every generated paper's ground truth, optionally just the mcq or written ones."""
    out = []
    for name in SETS:
        for path in sorted((SYNTHETIC / name / "ground_truth").glob("*.json")):
            if paper_type is None:
                out.append(path)
            else:
                if json.loads(path.read_text(encoding="utf-8")).get("paper_type") == paper_type:
                    out.append(path)
    return out

def pdf_for(ground_truth: Path, name: str) -> Path:
    return ground_truth.parent.parent / "pdfs" / name

@pytest.fixture(scope="session")
def have_synthetic() -> bool:
    return any((SYNTHETIC / name / "pdfs").is_dir() for name in SETS)

needs_synthetic = pytest.mark.skipif(
    not any((SYNTHETIC / name / "pdfs").is_dir() for name in SETS),
    reason="the generated papers are not in data/synthetic/")

# ------------------------------------------------------------------------ fakes

class FakeEmbedder:
    """Deterministic unit vectors from a bag of words.

    Not a stand-in for MiniLM's judgement -- it has none -- but it has the two
    properties the code under test actually depends on: the same text always gives the
    same vector, and the vectors are unit length, so `similarity = 1 - distance` holds
    and a retrieval test can assert on a real number.
    """
    model_name = "fake-embedder"
    dimensions = 48

    def count_tokens(self, text: str) -> int:
        return len(text.split()) + 2

    def _vector(self, text: str) -> list[float]:
        out = [0.0] * self.dimensions
        for word in text.lower().split():
            digest = hashlib.sha1(word.encode()).digest()
            out[digest[0] % self.dimensions] += 1.0
        length = math.sqrt(sum(v * v for v in out)) or 1.0
        return [v / length for v in out]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

class FakeLLM:
    """Replays a scripted answer, token by token, and records what it was asked."""

    def __init__(self, reply: str = "A stand-in answer. [1]") -> None:
        self.reply = reply
        self.calls: list[list[dict[str, str]]] = []

    def stream(self, messages):
        self.calls.append(messages)
        for word in self.reply.split(" "):
            yield word + " "

    @property
    def last_system(self) -> str:
        return self.calls[-1][0]["content"]

    def check(self) -> None:
        return None

@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()

@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()

@pytest.fixture
def store(make_settings, embedder):
    """A real Chroma collection in tmp_path, filled through the real Store."""
    from biobot.index.store import Store
    settings = make_settings()
    return Store(settings.db_dir, settings.collection, embedder.model_name)

@pytest.fixture
def repo(make_settings):
    from biobot.db.repo import Repo
    settings = make_settings()
    settings.var_dir.mkdir(parents=True, exist_ok=True)
    return Repo(settings.db_url)
