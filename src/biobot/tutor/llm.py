"""Ollama, locally. The one place the model is called.

The model is not the product -- it is a setting, and the evals decide when to replace
it. So its name appears here and in .env, never inside a prompt and never inside a chunk
id, and everything above this file talks to `stream(messages)` without knowing which
model answered.

num_ctx is passed explicitly. Ollama's default window is smaller than this project's,
and a prompt built for 8192 tokens sent into a 2048-token window is cut from the front
without a word -- which is the failure context.py exists to prevent, so it would be a
poor joke to lose the instructions here instead.
"""
from __future__ import annotations

from collections.abc import Iterator

from ..config import Settings, get_settings

class OllamaNotRunning(RuntimeError):
    """Ollama is not answering, or does not have the model."""

class Ollama:
    def __init__(self, model: str, host: str, num_ctx: int, answer_tokens: int) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.num_ctx = num_ctx
        self.answer_tokens = answer_tokens

    def _client(self):
        from langchain_ollama import ChatOllama
        return ChatOllama(model=self.model, base_url=self.host, num_ctx=self.num_ctx,
                          num_predict=self.answer_tokens, temperature=0.2)

    def check(self) -> None:
        """Is Ollama up, and does it have the model? Called once at startup, so the error
        arrives before a student has typed a question rather than after."""
        import urllib.error
        import urllib.request
        import json
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=5) as response:
                tags = json.loads(response.read())
        except (urllib.error.URLError, OSError) as e:
            raise OllamaNotRunning(
                f"Ollama is not answering at {self.host} ({e}). Start it with `ollama serve`, "
                "or set OLLAMA_HOST.") from e
        names = {m.get("name", "").split(":")[0] for m in tags.get("models", [])}
        names |= {m.get("name", "") for m in tags.get("models", [])}
        if self.model not in names and self.model.split(":")[0] not in names:
            raise OllamaNotRunning(
                f"Ollama is running but does not have {self.model!r}. "
                f"Run `ollama pull {self.model}`, or set OLLAMA_MODEL to one it has "
                f"({', '.join(sorted(n for n in names if n)) or 'none installed'}).")

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        for chunk in self._client().stream(messages):
            text = getattr(chunk, "content", "")
            if text:
                yield text

def get_llm(settings: Settings | None = None) -> Ollama:
    settings = settings or get_settings()
    return Ollama(settings.ollama_model, settings.ollama_host,
                  settings.num_ctx, settings.answer_tokens)
