"""The FastAPI app. Localhost only.

Binding to 127.0.0.1 is in the settings and is checked here as well, because the
difference between this app on a laptop and this app on a network is the difference
between a private revision tool and a public copy of Cambridge's papers with no login,
no rate limit and a copyright decision nobody has made. Going online is a different
product.

The store, the embedder and the tutor are built once on startup. The three web files are
served from web/ with no build step.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..config import Settings, get_settings
from .deps import build_services
from .routes import admin, chat, chats, feedback, sources

WEB = Path(__file__).resolve().parents[3] / "web"

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Built once, here, and shared by every request: constructing a sentence-transformer
    # and reopening Chroma per request costs seconds and holds several copies of the
    # model at once. Services already on the app are left alone, so a caller that has
    # its own -- a test, or an embedded use -- is not made to load a model it replaced.
    if getattr(app.state, "services", None) is None:
        app.state.services = build_services(app.state.settings)
    for warning in app.state.services.warnings:
        print(f"biobot: {warning}")
    if not app.state.services.ollama_ready:
        print(f"biobot: {app.state.services.ollama_error}")
    yield

def create_app(settings: Settings | None = None, services=None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="biobot", version="3.0.0",
                  description="A local corrective-RAG tutor for Cambridge AS science.",
                  lifespan=lifespan)
    app.state.settings = settings
    app.state.services = services

    for router in (chat.router, chats.router, sources.router, feedback.router, admin.router):
        app.include_router(router, prefix="/api")

    @app.exception_handler(ValueError)
    async def _value_error(request, exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    # Cropped figures, so a source card can show the picture its question refers to.
    figures = settings.figures_dir
    figures.mkdir(parents=True, exist_ok=True)
    app.mount("/figures", StaticFiles(directory=str(figures)), name="figures")

    if (WEB / "static").is_dir():
        app.mount("/static", StaticFiles(directory=str(WEB / "static")), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        page = WEB / "index.html"
        if not page.is_file():
            return JSONResponse(status_code=404,
                                content={"detail": f"web/index.html is missing (looked in {WEB})"})
        return FileResponse(page)

    return app

def serve(settings: Settings | None = None, reload: bool = False) -> None:
    import uvicorn
    settings = settings or get_settings()
    host = settings.host
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(
            f"BIOBOT_HOST is {host!r}. This build binds to localhost only: it has no "
            "logins, no rate limits and no copyright decision behind it, and the papers "
            "it serves are not yours to publish. Put it behind those first.")
    uvicorn.run(create_app(settings), host=host, port=settings.port, reload=reload)

app = None   # built by create_app(); uvicorn is given the object, not this name
