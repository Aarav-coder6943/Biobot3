"""cli.py: what each subcommand prints, what it returns, and that a bad setting is reported, not raised."""
import os
import sys
from dataclasses import fields

import pytest

from biobot import __version__, cli, config

ENV_NAMES = ("OLLAMA_MODEL", "OLLAMA_HOST", "OLLAMA_NUM_CTX", "EMBED_MODEL", "INCLUDE_SYNTHETIC")

@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Hermetic settings, as in test_config: no real .env, no leftover BIOBOT_* variables."""
    for name in list(os.environ):
        if name.startswith("BIOBOT_") or name in ENV_NAMES:
            monkeypatch.delenv(name)
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()

def use_tmp_dirs(monkeypatch, tmp_path):
    """Point every writable path at tmp_path, so no test ever creates folders in the project."""
    for name, sub in (("BIOBOT_DATA_DIR", "data"), ("BIOBOT_DB_DIR", "vdb"), ("BIOBOT_VAR_DIR", "var")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    config.get_settings.cache_clear()

def test_no_command_prints_the_help_and_does_nothing(capsys):
    assert cli.main([]) == 1
    out = capsys.readouterr().out
    assert out.startswith("usage: biobot") and "init" in out and "config" in out

def test_version_comes_from_the_package(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"biobot {__version__}"

def test_init_creates_the_folders_and_says_which(capsys, monkeypatch, tmp_path):
    use_tmp_dirs(monkeypatch, tmp_path)
    settings = config.get_settings()
    assert cli.main(["init"]) == 0
    out = capsys.readouterr().out
    assert all(d.is_dir() for d in settings.dirs)
    assert out.count("created") == len(settings.dirs) + 1       # one line each, plus the summary
    assert f"{len(settings.dirs)} created, 0 already there" in out

def test_init_run_twice_creates_nothing_the_second_time(capsys, monkeypatch, tmp_path):
    use_tmp_dirs(monkeypatch, tmp_path)
    settings = config.get_settings()
    cli.main(["init"])
    capsys.readouterr()
    assert cli.main(["init"]) == 0
    out = capsys.readouterr().out
    assert f"0 created, {len(settings.dirs)} already there" in out

def test_init_leaves_the_synthetic_folder_alone(monkeypatch, tmp_path):
    use_tmp_dirs(monkeypatch, tmp_path)
    cli.main(["init"])
    assert not config.get_settings().synthetic_dir.exists()

def test_config_prints_every_setting_with_paths_relative_to_the_root(capsys):
    assert cli.main(["config"]) == 0
    rows = [line.split(maxsplit=1) for line in capsys.readouterr().out.splitlines()]
    shown = {row[0]: row[1].strip() for row in rows if len(row) == 2}
    assert {f.name for f in fields(config.Settings)} <= set(shown)
    assert (shown["data_dir"], shown["db_dir"], shown["var_dir"]) == ("data", "vector_db", "var")
    assert shown["root"] == str(config.ROOT)                    # the root itself stays absolute
    assert shown["collection"] == "as_stem_v3"

def test_a_path_outside_the_root_is_shown_in_full(capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("BIOBOT_DATA_DIR", str(tmp_path / "elsewhere"))
    config.get_settings.cache_clear()
    cli.main(["config"])
    assert str(tmp_path / "elsewhere") in capsys.readouterr().out

@pytest.mark.parametrize("command", ["config", "init"])
def test_a_bad_setting_is_reported_without_a_traceback(capsys, monkeypatch, command):
    monkeypatch.setenv("BIOBOT_TOP_K", "lots")
    assert cli.main([command]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("biobot: ") and "BIOBOT_TOP_K" in captured.err

def test_an_unknown_command_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["ingestt"])
    assert e.value.code == 2
    assert "invalid choice" in capsys.readouterr().err

def test_every_documented_command_is_registered(capsys):
    """The help is the contract: a command named there has to exist, and one that exists
    has to be reachable. This caught `ingest` arriving in the parser but not in COMMANDS."""
    assert cli.main([]) == 1
    help_text = capsys.readouterr().out
    for command in ("init", "config", "ingest", "ask", "serve", "eval"):
        assert command in help_text, f"{command} is missing from the help"
        assert command in cli.COMMANDS, f"{command} is in the parser but has no handler"

def test_help_does_not_import_torch_or_chroma():
    """`biobot --help` must stay instant on a machine that has never downloaded a model,
    so every heavy import lives inside the command that needs it."""
    import subprocess
    code = ("import sys, biobot.cli; "
            "print(','.join(m for m in ('torch', 'chromadb', 'sentence_transformers', "
            "'fastapi') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=str(config.ROOT))
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "", f"importing biobot.cli pulled in {out.stdout.strip()}"
