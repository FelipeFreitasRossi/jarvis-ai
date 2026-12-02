import asyncio
import time

from pydantic import BaseModel, Field

from app.ai.tools import ToolContext, ToolRegistry
from app.security.permissions import PermissionLevel


class EchoArgs(BaseModel):
    text: str = Field(min_length=1)
    times: int = Field(1, ge=1, le=3)


def _registry():
    reg = ToolRegistry()

    @reg.tool("echo", "repete", args=EchoArgs)
    def echo(args: EchoArgs):
        return args.text * args.times

    @reg.tool("dangerous", "apaga algo", level=PermissionLevel.SENSITIVE, args=EchoArgs,
              summarize=lambda a: f"Apagar {a.text}")
    def dangerous(args: EchoArgs):
        return "apagado"

    @reg.tool("slow", "lento", timeout=0.05)
    def slow(_args):
        time.sleep(0.5)

    @reg.tool("boom", "falha")
    async def boom(_args):
        raise RuntimeError("explodiu")

    return reg


def _ctx(approve: bool, audits: list):
    async def confirm(tool, summary, args, level):
        audits.append(("confirm", tool, summary))
        return approve

    return ToolContext(confirm=confirm, audit=lambda e: audits.append(e), default_timeout=2)


def run(coro):
    return asyncio.run(coro)


def test_valid_call_executes_and_audits():
    audits = []
    out = run(_registry().execute("echo", '{"text": "oi", "times": 2}', _ctx(True, audits)))
    assert out == {"ok": True, "data": "oioi"}
    assert audits[-1]["status"] == "ok"


def test_invalid_arguments_are_rejected():
    audits = []
    out = run(_registry().execute("echo", '{"text": "", "times": 9}', _ctx(True, audits)))
    assert out["ok"] is False and "inválidos" in out["error"]


def test_malformed_json_is_rejected():
    out = run(_registry().execute("echo", "{nao é json", _ctx(True, [])))
    assert out["ok"] is False


def test_unknown_tool():
    out = run(_registry().execute("rm_rf", "{}", _ctx(True, [])))
    assert out["ok"] is False and "desconhecida" in out["error"]


def test_sensitive_tool_requires_confirmation_and_respects_denial():
    audits = []
    out = run(_registry().execute("dangerous", '{"text": "x"}', _ctx(False, audits)))
    assert out["ok"] is False
    assert audits[0] == ("confirm", "dangerous", "Apagar x")
    assert audits[-1]["status"] == "denied"


def test_sensitive_tool_runs_after_approval():
    out = run(_registry().execute("dangerous", '{"text": "x"}', _ctx(True, [])))
    assert out == {"ok": True, "data": "apagado"}


def test_timeout_enforced():
    audits = []
    out = run(_registry().execute("slow", "{}", _ctx(True, audits)))
    assert out["ok"] is False and "tempo limite" in out["error"]
    assert audits[-1]["status"] == "timeout"


def test_exceptions_are_contained():
    out = run(_registry().execute("boom", "{}", _ctx(True, [])))
    assert out["ok"] is False and "explodiu" in out["error"]


def test_disabled_tool_blocked_and_hidden_from_model():
    reg = _registry()
    reg.set_enabled("echo", False)
    out = run(reg.execute("echo", '{"text": "a"}', _ctx(True, [])))
    assert out["ok"] is False
    assert "echo" not in [t["function"]["name"] for t in reg.openai_tools()]


def test_openai_schema_shape():
    schema = _registry().get("echo").openai_schema()
    assert schema["type"] == "function"
    params = schema["function"]["parameters"]
    assert params["type"] == "object" and "text" in params["properties"]
