"""biobot: a local RAG tutor for Cambridge AS Biology, Chemistry and Physics.

Nothing heavy is imported here: `import biobot` must stay cheap, because
setuptools reads __version__ out of this module at build time, before the
dependencies are installed.
"""
from __future__ import annotations

__version__ = "3.0.0"

__all__ = ["__version__"]
