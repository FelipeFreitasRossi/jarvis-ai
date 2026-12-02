"""Ponto de entrada do backend JARVIS.

Execução:  python -m app.main   (a partir de backend/)
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import routes, voice_apps, ws
from app.core.container import build_container
from app.core.logging_setup import setup_logging
from app.core.version import APP_VERSION
from app.database.db import init_db

log = logging.getLogger("jarvis")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging()   # idempotente; garante logs também quando o app é usado em testes
    init_db()
    container = build_container()
    ai = container.engine.status()
    log.info("Assistente iniciado. IA: %s (%s)", "disponível" if ai["available"] else "indisponível", ai["model"])
    if not ai["available"]:
        log.warning("Configure OPENAI_API_KEY em backend/.env para habilitar o chat com IA.")

    metrics_task = asyncio.create_task(ws.metrics_loop())
    container.reminders.start()
    # Carrega a IA embutida em segundo plano para a primeira resposta sair rápida.
    engine = container.engine
    if container.settings.embedded_ai:
        engine.local.server.kill_orphans()
    if container.settings.embedded_ai and engine.client is not None:
        asyncio.get_running_loop().run_in_executor(None, engine.warmup)
    try:
        yield
    finally:
        metrics_task.cancel()
        container.engine.local.shutdown()   # encerra o motor de IA junto com o backend
        with contextlib.suppress(asyncio.CancelledError):
            await metrics_task
        log.info("Assistente encerrado.")


def create_app() -> FastAPI:
    from app.core.config import get_settings

    settings = get_settings()
    app = FastAPI(title="J.A.R.V.I.S. AI", version=APP_VERSION, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin, "http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "PUT", "PATCH"],
        allow_headers=["Content-Type"],
    )
    app.include_router(routes.router)
    app.include_router(voice_apps.router)
    app.include_router(ws.router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    from app.core.config import get_settings

    s = get_settings()
    # Escuta apenas em 127.0.0.1 por padrão: o JARVIS não deve ficar exposto na rede.
    setup_logging()
    # log_config=None: o Uvicorn usa a nossa configuração de logging (evita o erro "Logging error" no console).
    uvicorn.run("app.main:app", host=s.host, port=s.port, reload=False, log_level="info", log_config=None)
