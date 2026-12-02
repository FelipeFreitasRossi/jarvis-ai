"""Endpoints REST."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.profiles import AGENTS
from app.core.container import get_container
from app.core.version import APP_VERSION
from app.memory import conversations as store
from app.monitoring.system import monitor

router = APIRouter(prefix="/api")

# Módulos e a etapa do roadmap em que ficam operacionais. A interface usa isso
# para mostrar com honestidade o que já funciona e o que ainda está pendente.
MODULE_STAGES = {
    "core": 1, "chat": 2, "voice": 3, "wake_word": 4, "computer": 5, "memory": 6,
    "browser": 7, "monitoring": 8, "vision": 9, "automation": 10, "agents": 10,
}


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    conversation_id: int | None = None


class ConfirmRequest(BaseModel):
    approved: bool


@router.get("/health")
async def health():
    from app.core.assistant import get_name

    return {"status": "ok", "version": APP_VERSION, "name": get_name()}


@router.get("/diagnostics")
async def diagnostics(deep: bool = False):
    from app.core import diagnostics as diag

    return await diag.run(get_container(), deep=deep)


@router.get("/status")
async def status():
    c = get_container()
    return {
        "state": c.bus.state.value,
        "ai": c.engine.status(),
        "modules": {
            "core": {"available": True, "stage": 1},
            "chat": {"available": c.engine.status()["available"], "stage": 2},
            "monitoring": {"available": True, "stage": 8, "note": "Métricas básicas ativas; painel completo na Etapa 8."},
            "voice": {"available": True, "stage": 3, "note": "Fala neural (Edge TTS) e escuta pelo navegador."},
            "wake_word": {"available": True, "stage": 4, "note": "Palavra de ativação (o nome do assistente) detectada pelo reconhecimento do navegador."},
            "computer": {"available": True, "stage": 5, "note": "Aplicativos, janelas, pastas e sites. Gestão de arquivos ainda pendente."},
            **{
                name: {"available": False, "stage": stage, "note": f"Planejado para a Etapa {stage}."}
                for name, stage in MODULE_STAGES.items()
                if name not in {"core", "chat", "monitoring", "voice", "wake_word", "computer"}
            },
        },
        "allowed_dirs": [str(p) for p in c.paths.allowed_dirs],
    }


@router.post("/chat")
async def chat(req: ChatRequest):
    c = get_container()
    return await c.engine.handle(req.text, req.conversation_id, source="text")


@router.get("/commands")
async def commands():
    from app.ai.skills import CATALOG
    from app.core.assistant import get_name

    name = get_name()
    return [{**c, "examples": [e.replace("Jarvis", name) for e in c["examples"]]} for c in CATALOG]


class AssistantIn(BaseModel):
    name: str = Field(min_length=2, max_length=20)


@router.get("/assistant")
async def assistant_get():
    from app.core.assistant import DEFAULT_NAME, get_name, wake_words

    return {"name": get_name(), "default": DEFAULT_NAME, "wake_words": wake_words()}


@router.put("/assistant")
async def assistant_put(body: AssistantIn):
    from app.core.assistant import set_name, wake_words

    try:
        name = set_name(body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"name": name, "wake_words": wake_words()}


@router.get("/ai/models")
async def ai_models():
    engine = get_container().engine
    return {"provider": engine.settings.ai_provider, "status": engine.status(), "models": engine.local.catalog()}


@router.post("/ai/models/{model_id}/download")
async def ai_model_download(model_id: str):
    from app.ai.local_llm import MODEL_IDS

    local = get_container().engine.local
    if model_id not in MODEL_IDS:
        raise HTTPException(404, "Modelo desconhecido")
    current = local.downloads.get(model_id)
    if current and current["state"] == "downloading":
        return current
    task = asyncio.create_task(local.download(model_id))
    task.add_done_callback(lambda t: t.exception())
    await asyncio.sleep(0)
    return local.downloads.get(model_id) or {"state": "downloading", "progress": 0}


@router.post("/ai/runtime/install")
async def ai_runtime_install():
    engine = get_container().engine
    state = engine.local.server.install_state
    if state.get("state") == "downloading":
        return state

    async def run():
        await asyncio.to_thread(engine.local.install_runtime)
        if engine.client is not None:
            await asyncio.get_running_loop().run_in_executor(None, engine.warmup)

    task = asyncio.create_task(run())
    task.add_done_callback(lambda t: t.exception())
    await asyncio.sleep(0)
    return engine.local.server.install_state or {"state": "downloading", "progress": 0}


@router.post("/ai/models/import")
async def ai_model_import():
    """Importa um modelo baixado pelo navegador (procura na pasta Downloads)."""
    from pathlib import Path

    from app.computer.media import known_folder

    engine = get_container().engine
    folders = [f for f in {known_folder("downloads"), Path.home() / "Downloads"} if f]
    imported = await asyncio.to_thread(engine.local.import_from, folders)
    if imported is None:
        raise HTTPException(404, "Não encontrei o arquivo do modelo (.gguf) na pasta Downloads. "
                                 "Confira se o download no navegador terminou.")
    engine.local.select(imported)
    if engine.client is not None:
        asyncio.get_running_loop().run_in_executor(None, engine.warmup)
    return {"imported": imported, "status": engine.status()}


@router.post("/ai/models/{model_id}/select")
async def ai_model_select(model_id: str):
    engine = get_container().engine
    try:
        engine.local.select(model_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if engine.client is not None:
        asyncio.get_running_loop().run_in_executor(None, engine.warmup)
    return engine.status()


@router.get("/conversations")
async def conversations():
    return await asyncio.to_thread(store.list_conversations)


@router.get("/conversations/{conversation_id}/messages")
async def conversation_messages(conversation_id: int, limit: int = 200):
    return await asyncio.to_thread(store.recent_messages, conversation_id, min(limit, 1000))


@router.delete("/conversations/{conversation_id}")
async def remove_conversation(conversation_id: int):
    ok = await asyncio.to_thread(store.delete_conversation, conversation_id)
    if not ok:
        raise HTTPException(404, "Conversa não encontrada")
    return {"deleted": conversation_id}


@router.get("/system")
async def system_snapshot():
    return await asyncio.to_thread(monitor.snapshot)


@router.get("/system/processes")
async def system_processes(limit: int = 15, sort_by: str = "cpu"):
    if sort_by not in {"cpu", "memory"}:
        raise HTTPException(400, "sort_by deve ser 'cpu' ou 'memory'")
    return await asyncio.to_thread(monitor.top_processes, min(limit, 50), sort_by)


@router.get("/tools")
async def tools():
    return get_container().registry.describe()


@router.get("/agents")
async def agents():
    return [
        {"id": a.id, "name": a.name, "role": a.role, "stage": a.stage, "enabled": a.enabled}
        for a in AGENTS.values()
    ]


@router.get("/logs/actions")
async def action_logs(limit: int = 100):
    return await asyncio.to_thread(store.list_audit, min(limit, 500))


@router.get("/confirmations")
async def pending_confirmations():
    return get_container().confirmations.pending()


@router.post("/confirmations/{confirmation_id}")
async def resolve_confirmation(confirmation_id: str, req: ConfirmRequest):
    if not get_container().confirmations.resolve(confirmation_id, req.approved):
        raise HTTPException(404, "Confirmação inexistente ou expirada")
    return {"id": confirmation_id, "approved": req.approved}
