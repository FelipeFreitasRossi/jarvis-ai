"""Testa o laço de raciocínio com um cliente de IA falso (sem rede)."""
import asyncio
import json

from app.ai.engine import EXTERNAL_MISSING_MESSAGE, JarvisEngine
from app.ai.tools import ToolRegistry
from app.core.config import get_settings
from app.core.events import EventBus
from app.database.db import init_db
from app.memory import conversations as store
from app.security.permissions import ConfirmationManager

init_db()


class FakeClient:
    """Primeiro pede uma ferramenta; depois responde usando o resultado."""

    def __init__(self):
        self.calls = []

    async def complete(self, messages, tools):
        self.calls.append(messages)
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        if not tool_msgs:
            return {"content": None, "tool_calls": [{"id": "c1", "name": "cpu", "arguments": "{}"}]}
        data = json.loads(tool_msgs[-1]["content"])
        return {"content": f"CPU em {data['data']['percent']}%.", "tool_calls": []}


def _engine(client):
    reg = ToolRegistry()

    @reg.tool("cpu", "uso de cpu", agent="core")
    def cpu(_args):
        return {"percent": 18}

    bus = EventBus()
    events = []

    async def sub(msg):
        events.append(msg)

    bus.subscribe(sub)
    return JarvisEngine(get_settings(), reg, bus, ConfirmationManager(1), client=client), events


def test_tool_loop_produces_verified_answer_and_persists():
    client = FakeClient()
    engine, events = _engine(client)
    msg = asyncio.run(engine.handle("Como está meu computador?"))
    assert msg["content"] == "CPU em 18%."
    history = store.recent_messages(msg["conversation_id"], 10)
    assert [m["role"] for m in history] == ["user", "assistant"]
    types = [e["type"] for e in events]
    assert "tool_started" in types and "tool_finished" in types
    assert any(e["type"] == "state" and e["payload"]["state"] == "executing" for e in events)
    assert any(a["tool"] == "cpu" and a["status"] == "ok" for a in store.list_audit(20))


def test_conversation_continuity_sends_history():
    client = FakeClient()
    engine, _ = _engine(client)
    first = asyncio.run(engine.handle("primeira"))
    asyncio.run(engine.handle("segunda", first["conversation_id"]))
    last_call = client.calls[-1]
    user_texts = [m["content"] for m in last_call if m["role"] == "user"]
    assert user_texts == ["primeira", "segunda"]


def test_without_api_key_explains_how_to_configure():
    engine, _ = _engine(None)  # settings de teste sem chave
    msg = asyncio.run(engine.handle("me fale sobre astronomia"))   # "oi" agora é respondido direto
    assert msg["content"] == EXTERNAL_MISSING_MESSAGE
    assert engine.status()["available"] is False


def test_secrets_are_not_persisted():
    engine, _ = _engine(None)
    msg = asyncio.run(engine.handle("guarde minha senha: hunter2"))
    stored = store.recent_messages(msg["conversation_id"], 10)
    assert all("hunter2" not in m["content"] for m in stored)


def test_step_limit_is_respected():
    class Loop:
        async def complete(self, messages, tools):
            return {"content": None, "tool_calls": [{"id": "x", "name": "cpu", "arguments": "{}"}]}

    engine, _ = _engine(Loop())
    msg = asyncio.run(engine.handle("loop infinito"))
    assert "limite de etapas" in msg["content"]


def test_direct_open_command_works_without_ai():
    from pydantic import BaseModel

    class OpenArgs(BaseModel):
        name: str

    reg = ToolRegistry()
    opened = []

    @reg.tool("open_app", "abre", args=OpenArgs)
    def open_app(args):
        opened.append(args.name)
        return {"opened": "Spotify", "verified": True}

    engine = JarvisEngine(get_settings(), reg, EventBus(), ConfirmationManager(1), client=None)
    msg = asyncio.run(engine.handle("Jarvis, abrir Spotify", source="voice"))
    assert opened == ["spotify"]
    assert msg["content"] == "Pronto, Spotify aberto."
    assert any(a["tool"] == "open_app" and a["status"] == "ok" for a in store.list_audit(20))
