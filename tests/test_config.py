"""config.py: defaults, overrides, validation, path rules, and that .env.example matches the code."""
import os
from pathlib import Path

import pytest
from dotenv import dotenv_values

from biobot import config

ENV_NAMES = ("OLLAMA_MODEL", "OLLAMA_HOST", "OLLAMA_NUM_CTX", "EMBED_MODEL", "INCLUDE_SYNTHETIC")

@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Hermetic settings: no real .env, no BIOBOT_* variables left over from the shell."""
    for name in list(os.environ):
        if name.startswith("BIOBOT_") or name in ENV_NAMES:
            monkeypatch.delenv(name)
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()

def test_defaults():
    s = config.get_settings()
    assert (s.num_ctx, s.answer_tokens, s.history_turns, s.top_k) == (8192, 1024, 3, 4)
    assert (s.sim_strong, s.sim_weak, s.mmr_lambda) == (0.50, 0.30, 0.7)
    assert (s.host, s.port) == ("127.0.0.1", 8000)
    assert s.include_synthetic is False and s.auto_approve is True
    assert s.collection == "as_stem_v3"
    assert s.db_url == f"sqlite:///{s.var_dir / 'biobot.db'}"


def test_paths_come_from_the_project_root_not_the_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    s = config.get_settings()
    assert s.data_dir == config.ROOT / "data"
    assert s.db_dir == config.ROOT / "vector_db"
    assert s.var_dir == config.ROOT / "var"

def test_overrides(monkeypatch):
    
    monkeypatch.setenv("OLLAMA_NUM_CTX", "4096")
    monkeypatch.setenv("INCLUDE_SYNTHETIC", "Yes")
    monkeypatch.setenv("BIOBOT_PORT", "9000")
    s = config.get_settings()
    assert (s.num_ctx, s.include_synthetic, s.port) == (4096, True, 9000)

@pytest.mark.parametrize("name, value, fragment", [
    ("OLLAMA_NUM_CTX", "1000", ">= 2048"),
    ("BIOBOT_PORT", "http", "must be an integer"),
    ("BIOBOT_MMR_LAMBDA", "1.5", "between"),
    ("INCLUDE_SYNTHETIC", "maybe", "true or false")
])

def test_bad_values_are_refused_with_the_name(monkeypatch, name, value, fragment):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError) as e:
        config.get_settings()
    assert name in str(e.value) and fragment in str(e.value)

def test_weak_band_must_be_below_strong(monkeypatch):
    monkeypatch.setenv("BIOBOT_SIM_WEAK", "0.6")
    with pytest.raises(ValueError, match="must be below"):
        config.get_settings()

def test_db_url_forms(monkeypatch):
    monkeypatch.setenv("BIOBOT_DB_URL", "sqlite:///var/other.db")          # relative: read from the root
    assert config.get_settings().db_url == f"sqlite:///{config.ROOT / 'var/other.db'}"
    config.get_settings.cache_clear()
    monkeypatch.setenv("BIOBOT_DB_URL", "sqlite:///:memory:")               # left alone
    assert config.get_settings().db_url == "sqlite:///:memory:"
    config.get_settings.cache_clear()
    monkeypatch.setenv("BIOBOT_DB_URL", "postgresql://u:p@host/db")         # left alone
    assert config.get_settings().db_url == "postgresql://u:p@host/db"

def test_ensure_dirs_makes_what_is_needed_and_not_the_synthetic_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("BIOBOT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("BIOBOT_DB_DIR", str(tmp_path / "vdb"))
    monkeypatch.setenv("BIOBOT_VAR_DIR", str(tmp_path / "var"))
    s = config.get_settings()
    s.ensure_dirs()
    for sub in config.SUBJECT_DIRS:
        assert s.subject_raw_dir(sub).is_dir()
    for d in (s.notes_dir, s.processed_dir, s.figures_dir, s.db_dir, s.var_dir):
        assert d.is_dir()
    assert not s.synthetic_dir.exists()        # generated data is put there by hand, never created for you

def test_env_example_matches_the_code_defaults(monkeypatch):
    expected = config.get_settings()
    config.get_settings.cache_clear()
    example = dotenv_values(config.ROOT / ".env.example")
    assert example, ".env.example has no active settings"
    for name, value in example.items():
        monkeypatch.setenv(name, value)
    assert config.get_settings() == expected
    


