"""Endpoints de voz (síntese) e de aplicativos para a interface."""
from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.container import get_container
from app.voice import tts

router = APIRouter(prefix="/api")


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice: str | None = None
    local_voice: str | None = Field(None, max_length=40, pattern=r"^[a-z0-9_-]+$")
    rate: int = Field(0, ge=-50, le=50)
    pitch: int = Field(0, ge=-20, le=20)
    engine: Literal["auto", "edge", "piper"] | None = None


@router.get("/tts/voices")
async def tts_voices():
    c = get_container()
    s = c.settings
    return {
        "voices": await tts.list_online_voices(),
        "local_voices": c.tts.piper.catalog(),
        "default_local": s.piper_voice,
        "default": tts.validate_voice(None, s.tts_voice),
        "default_rate": s.tts_rate,
        "default_pitch": s.tts_pitch,
        "default_engine": s.tts_engine,
    }


@router.get("/tts/status")
async def tts_status():
    return get_container().tts.status()


@router.post("/tts")
async def synthesize(req: TTSRequest):
    c = get_container()
    voice = tts.validate_voice(req.voice, c.settings.tts_voice)
    try:
        result = await c.tts.synthesize(req.text, voice, req.rate, req.pitch, req.engine, req.local_voice)
    except tts.TTSUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    if result is None:
        return Response(status_code=204)
    return Response(
        content=result.audio,
        media_type=result.mime,
        headers={"Cache-Control": "no-store", "X-TTS-Engine": result.engine},
    )


@router.post("/tts/local-voices/{voice_id}/download")
async def download_local_voice(voice_id: str):
    piper = get_container().tts.piper
    if voice_id not in {v["id"] for v in tts.LOCAL_VOICES}:
        raise HTTPException(404, "Voz local desconhecida")
    current = piper.downloads.get(voice_id)
    if current and current["state"] == "downloading":
        return current
    task = asyncio.create_task(piper.download(voice_id))
    task.add_done_callback(lambda t: t.exception())  # erro já fica registrado no estado do download
    await asyncio.sleep(0)
    return piper.downloads.get(voice_id) or {"state": "downloading", "progress": 0}


async def _run(name: str, args: dict) -> dict:
    out = await get_container().engine.run_tool(name, args)
    if not out["ok"]:
        raise HTTPException(400, out["error"])
    return out["data"]


@router.get("/apps")
async def apps(query: str = ""):
    return await _run("search_installed_apps", {"query": query[:100]})


class OpenRequest(BaseModel):
    id: str = Field(min_length=1, max_length=200)


@router.post("/apps/open")
async def open_app(req: OpenRequest):
    return await _run("open_app_by_id", {"id": req.id})


@router.get("/apps/windows")
async def open_windows():
    return await _run("list_open_windows", {})


class WindowRequest(BaseModel):
    app: str = Field(min_length=1, max_length=100)
    action: Literal["focus", "minimize", "maximize", "restore", "close", "force_close"]


@router.post("/apps/window")
async def window(req: WindowRequest):
    if req.action == "close":
        return await _run("close_app", {"app": req.app})
    if req.action == "force_close":
        return await _run("force_close_app", {"app": req.app})
    return await _run("window_action", {"app": req.app, "action": req.action})
