"""What the app loads once, at startup.

The store, the embedder and the tutor are built when the server starts and shared by
every request. Building them per request would reload a sentence-transformer and reopen
Chroma on each question -- seconds of latency for nothing, and several copies of the
model resident at once.

Ollama is checked here too, and the result is kept rather than raised. The server still
starts when Ollama is down, so the screen can say so plainly instead of failing to load;
what it must not do is let a question reach the model and return a connection error
dressed up as an answer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import Request

from ..config import Settings, get_settings
from ..db.repo import Repo, get_repo
from ..index.embed import Embedder, get_embedder
from ..index.store import Store, get_store
from ..retrieve.retriever import Retriever
from ..tutor.agent import Tutor
from ..tutor.llm import Ollama, OllamaNotRunning, get_llm

@dataclass
class Services:
    settings: Settings
    store: Store
    embedder: Embedder
    repo: Repo
    tutor: Tutor
    llm: Ollama
    ollama_error: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def ollama_ready(self) -> bool:
        return self.ollama_error is None

def build_services(settings: Settings | None = None) -> Services:
    settings = settings or get_settings()
    store = get_store(settings)
    embedder = get_embedder(settings.embed_model)
    repo = get_repo(settings)
    llm = get_llm(settings)
    retriever = Retriever(store, embedder, settings)
    tutor = Tutor(retriever, llm, settings)

    error = None
    try:
        llm.check()
    except OllamaNotRunning as e:
        error = str(e)

    services = Services(settings=settings, store=store, embedder=embedder, repo=repo,
                        tutor=tutor, llm=llm, ollama_error=error)
    try:
        if store.count() == 0:
            services.warnings.append(
                "The vector store is empty. Run `biobot ingest` before asking anything: "
                "with no papers indexed every question grades as not covered.")
    except Exception as e:
        services.warnings.append(f"The vector store could not be opened: {e}")
    return services

def services(request: Request) -> Services:
    """FastAPI dependency: the services built at startup.

    The annotation is load-bearing. Without it FastAPI cannot tell that `request` is the
    request, reads it as a query parameter instead, and every endpoint that depends on
    this answers 422 asking the caller to supply one.
    """
    return request.app.state.services
