"""Small helpers shared by test files (tests/ is on the import path)."""
from pathlib import Path

def touch(*paths: Path) -> None:
    """Create empty files, and their folders. discover() never opens a file, so empty is enough."""
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")

        