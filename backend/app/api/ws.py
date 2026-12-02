"""Canal WebSocket em tempo real.

Mensagens do cliente:
  {"type": "chat", "text": "...", "conversation_id": 1 | null}
  {"type": "confirm", "id": "<confirmation id>", "approved": true}
  {"type": "cancel"}
  {"type": "ping"}

Eventos do servidor:
  hello, state, message, tool_started, tool_finished,
  confirmation_request, confirmation_resolved, metrics, error, pong
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.container import get_container

log = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    c = get_container()
    origin = ws.headers.get("origin")
    if origin and not _origin_allowed(origin, c.settings.frontend_origin, c.settings.port):
        await ws.close(code=4403)
        return

    await ws.accept()
    send_lock = asyncio.Lock()

    async def send(message: dict) -> None:
        async with send_lock:
            await ws.send_text(json.dumps(message, ensure_ascii=False, default=str))

    c.bus.subscribe(send)
    tasks: set[asyncio.Task] = set()
    try:
        await send({"type": "hello", "payload": {
            "state": c.bus.state.value,
            "ai": c.engine.status(),
            "pending_confirmations": c.confirmations.pending(),
        }})

        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await send({"type": "error", "payload": {"message": "JSON inválido"}})
                continue

            kind = data.get("type")
            if kind == "chat":
                text = str(data.get("text", ""))[:8000]
                conv_id = data.get("conversation_id")
                conv_id = int(conv_id) if isinstance(conv_id, (int, str)) and str(conv_id).isdigit() else None
                if len(tasks) >= 5:
                    await send({"type": "error", "payload": {"message": "Muitos pedidos ao mesmo tempo; aguarde um instante."}})
                    continue
                # Cada pedido roda em paralelo: comandos diretos respondem na hora,
                # perguntas para a IA entram na fila.
                task = asyncio.create_task(c.engine.handle(text, conv_id, source="voice" if data.get("source") == "voice" else "text"))
                tasks.add(task)
                task.add_done_callback(tasks.discard)
            elif kind == "confirm":
                c.confirmations.resolve(str(data.get("id", "")), bool(data.get("approved")))
            elif kind == "cancel":
                for task in list(tasks):
                    task.cancel()
            elif kind == "ping":
                await send({"type": "pong", "payload": {}})
            else:
                await send({"type": "error", "payload": {"message": f"Tipo de mensagem desconhecido: {kind}"}})
    except WebSocketDisconnect:
        pass
    finally:
        c.bus.unsubscribe(send)


def _origin_allowed(origin: str, frontend_origin: str, port: int) -> bool:
    allowed = {
        frontend_origin.rstrip("/"),
        "http://localhost:5173", "http://127.0.0.1:5173",
        f"http://localhost:{port}", f"http://127.0.0.1:{port}",
    }
    return origin.rstrip("/") in allowed


async def metrics_loop() -> None:
    """Publica métricas reais do sistema periodicamente para todos os clientes."""
    from app.monitoring.system import monitor

    c = get_container()
    while True:
        try:
            snap = await asyncio.to_thread(monitor.snapshot)
            await c.bus.publish("metrics", snap)
        except Exception:
            log.exception("Falha ao coletar métricas")
        await asyncio.sleep(c.settings.metrics_interval_seconds)
