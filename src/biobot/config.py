"""Settings, read once from .env / environment.

Relative paths resolve from the project root (the folder holding
pyproject.toml), never from the current working directory, so `biobot`
behaves the same whichever folder you run it from.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# One raw-PDF folder per subject. These must equal the values of models.Subject.
SUBJECT_DIRS = ("biology", "chemistry", "physics")

def _find_root(start: Path) -> Path:
    for folder in (start, *start.parents):
        if (folder / "pyproject.toml").is_file():
            return folder
    return Path.cwd()  # installed without the source tree: fall back to CWD

ROOT = _find_root(Path(__file__).resolve().parent)

def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default)).expanduser()
    return p if p.is_absolute() else ROOT / p

def _int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from None
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value

def _float(name: str, default: float, lo: float, hi: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number, got {raw!r}") from None
    if not lo <= value <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi}, got {value}")
    return value

def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    word = raw.strip().lower()
    if word in ("1", "true", "yes", "on"):
        return True
    if word in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"{name} must be true or false, got {raw!r}")

def _db_url(var_dir: Path) -> str:
    """A relative sqlite path in BIOBOT_DB_URL is read from the project root, like every other path."""
    url = os.getenv("BIOBOT_DB_URL", "").strip()
    if not url:
        return f"sqlite:///{var_dir / 'biobot.db'}"
    prefix = "sqlite:///"
    if url.startswith(prefix):
        rest = url[len(prefix):]
        if rest and rest != ":memory:" and not Path(rest).is_absolute():
            return f"{prefix}{ROOT / rest}"
    return url

@dataclass(frozen=True)
class Settings:
    root: Path
    data_dir: Path
    db_dir: Path            # Chroma vector store
    var_dir: Path           # SQLite file, logs, eval outputs
    db_url: str             # chat / feedback database
    collection: str
    embed_model: str
    ollama_model: str
    ollama_host: str
    num_ctx: int            # the LLM's context window; prompts past it are cut silently
    answer_tokens: int      # most tokens one answer may use (also the budget held back from num_ctx)
    history_turns: int      # earlier question/answer pairs kept for follow-ups
    top_k: int              # chunks given to the LLM per question
    mmr_lambda: float       # 1.0 = pure relevance, lower = more variety between chunks
    sim_strong: float       # similarity at or above this: the question is well covered
    sim_weak: float         # below this: not covered by the papers
    include_synthetic: bool
    host: str
    port: int
    auto_approve: bool      # corrections usable straight away (True) or only once approved (False)

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    def subject_raw_dir(self, subject: str) -> Path:
        return self.raw_dir / subject

    @property
    def notes_dir(self) -> Path:
        return self.data_dir / "notes"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def figures_dir(self) -> Path:
        return self.data_dir / "figures"

    @property
    def synthetic_dir(self) -> Path:
        return self.data_dir / "synthetic"

    @property
    def dirs(self) -> tuple[Path, ...]:
        """Every folder biobot reads source files from or writes to, in the order to show them."""
        return (*(self.subject_raw_dir(s) for s in SUBJECT_DIRS),
                self.notes_dir, self.processed_dir, self.figures_dir, self.db_dir, self.var_dir)

    def ensure_dirs(self) -> None:
        for d in self.dirs:
            d.mkdir(parents=True, exist_ok=True)

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached so every module sees the same values.
    Tests that change env vars call get_settings.cache_clear() first."""
    load_dotenv(ROOT / ".env", override=False)  # real env vars win over .env
    sim_strong = _float("BIOBOT_SIM_STRONG", 0.50, 0.0, 1.0)
    sim_weak = _float("BIOBOT_SIM_WEAK", 0.30, 0.0, 1.0)
    if sim_weak >= sim_strong:
        raise ValueError(f"BIOBOT_SIM_WEAK ({sim_weak}) must be below BIOBOT_SIM_STRONG ({sim_strong})")
    var_dir = _path("BIOBOT_VAR_DIR", "var")
    return Settings(
        root=ROOT,
        data_dir=_path("BIOBOT_DATA_DIR", "data"),
        db_dir=_path("BIOBOT_DB_DIR", "vector_db"),
        var_dir=var_dir,
        db_url=_db_url(var_dir),
        collection=os.getenv("BIOBOT_COLLECTION", "as_stem_v3"),
        embed_model=os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:14b"),
        ollama_host=os.getenv("OLLAMA_HOST", "http://localhost:11434"),
        num_ctx=_int("OLLAMA_NUM_CTX", 8192, minimum=2048),
        answer_tokens=_int("BIOBOT_ANSWER_TOKENS", 1024, minimum=128),
        history_turns=_int("BIOBOT_HISTORY_TURNS", 3, minimum=0),
        top_k=_int("BIOBOT_TOP_K", 4),
        mmr_lambda=_float("BIOBOT_MMR_LAMBDA", 0.7, 0.0, 1.0),
        sim_strong=sim_strong,
        sim_weak=sim_weak,
        include_synthetic=_bool("INCLUDE_SYNTHETIC", False),
        host=os.getenv("BIOBOT_HOST", "127.0.0.1"),
        port=_int("BIOBOT_PORT", 8000, minimum=1),
        auto_approve=_bool("BIOBOT_AUTO_APPROVE", True),
    )
