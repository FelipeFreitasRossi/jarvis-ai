"""Registro de ferramentas com validação, permissões, timeout e auditoria.

A IA NUNCA executa código arbitrário: ela só pode chamar ferramentas
registradas aqui, cujos argumentos são validados por um modelo Pydantic
antes da execução.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ValidationError

from app.security.permissions import PermissionLevel
from app.security.redact import redact

log = logging.getLogger(__name__)

ConfirmFn = Callable[[str, str, dict[str, Any], PermissionLevel], Awaitable[bool]]
AuditFn = Callable[[dict[str, Any]], Awaitable[None] | None]
EmitFn = Callable[[str, dict[str, Any]], Awaitable[None]]


class NoArgs(BaseModel):
    pass


@dataclass
class ToolSpec:
    name: str
    description: str
    level: PermissionLevel
    agent: str
    args_model: type[BaseModel]
    func: Callable[..., Any]
    timeout: float | None = None
    summarize: Callable[[BaseModel], str] | None = None
    enabled: bool = True

    def openai_schema(self) -> dict[str, Any]:
        schema = self.args_model.model_json_schema()
        schema.pop("title", None)
        schema.setdefault("properties", {})
        schema.setdefault("type", "object")
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": schema},
        }


@dataclass
class ToolContext:
    confirm: ConfirmFn
    audit: AuditFn | None = None
    emit: EmitFn | None = None
    conversation_id: int | None = None
    default_timeout: float = 30.0
    extra: dict[str, Any] = field(default_factory=dict)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    # ---------------------------------------------------------------- registro
    def register(self, spec: ToolSpec) -> ToolSpec:
        if spec.name in self._tools:
            raise ValueError(f"Ferramenta duplicada: {spec.name}")
        self._tools[spec.name] = spec
        return spec

    def tool(
        self,
        name: str,
        description: str,
        level: PermissionLevel = PermissionLevel.SAFE,
        agent: str = "core",
        args: type[BaseModel] = NoArgs,
        timeout: float | None = None,
        summarize: Callable[[BaseModel], str] | None = None,
    ):
        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            self.register(ToolSpec(name, description, level, agent, args, func, timeout, summarize))
            return func

        return decorator

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def all(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def set_enabled(self, name: str, enabled: bool) -> None:
        spec = self._tools.get(name)
        if spec is None:
            raise KeyError(name)
        spec.enabled = enabled

    def openai_tools(self, agents: set[str] | None = None) -> list[dict[str, Any]]:
        return [
            t.openai_schema()
            for t in self._tools.values()
            if t.enabled and (agents is None or t.agent in agents)
        ]

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "level": t.level.value,
                "agent": t.agent,
                "enabled": t.enabled,
            }
            for t in self._tools.values()
        ]

    # ---------------------------------------------------------------- execução
    async def execute(self, name: str, raw_arguments: str | dict | None, ctx: ToolContext) -> dict[str, Any]:
        started = time.perf_counter()
        spec = self._tools.get(name)
        if spec is None:
            return {"ok": False, "error": f"Ferramenta desconhecida: {name}"}

        # 1) Parse + validação
        try:
            if isinstance(raw_arguments, str):
                data = json.loads(raw_arguments) if raw_arguments.strip() else {}
            else:
                data = raw_arguments or {}
            if not isinstance(data, dict):
                raise ValueError("Os argumentos devem ser um objeto JSON.")
            args = spec.args_model.model_validate(data)
        except (ValueError, ValidationError) as exc:
            await self._audit(ctx, spec, data if "data" in locals() else {}, "error", f"Argumentos inválidos: {exc}", started)
            return {"ok": False, "error": f"Argumentos inválidos para {name}: {exc}"}

        safe_args = redact(args.model_dump(mode="json"))

        # 2) Ferramenta desativada
        if not spec.enabled:
            await self._audit(ctx, spec, safe_args, "blocked", "Ferramenta desativada", started)
            return {"ok": False, "error": f"A ferramenta {name} está desativada nas configurações."}

        # 3) Confirmação para ações sensíveis
        if spec.level.requires_confirmation:
            summary = spec.summarize(args) if spec.summarize else f"Executar {name}"
            approved = await ctx.confirm(name, summary, safe_args, spec.level)
            if not approved:
                await self._audit(ctx, spec, safe_args, "denied", "Usuário não confirmou", started)
                return {"ok": False, "error": "Ação não confirmada pelo usuário. Nada foi executado."}

        # 4) Execução com limite de tempo
        timeout = spec.timeout or ctx.default_timeout
        try:
            if inspect.iscoroutinefunction(spec.func):
                result = await asyncio.wait_for(spec.func(args), timeout=timeout)
            else:
                result = await asyncio.wait_for(asyncio.to_thread(spec.func, args), timeout=timeout)
        except asyncio.TimeoutError:
            await self._audit(ctx, spec, safe_args, "timeout", f"Excedeu {timeout}s", started)
            return {"ok": False, "error": f"A ferramenta {name} excedeu o tempo limite de {timeout}s."}
        except PermissionError as exc:
            await self._audit(ctx, spec, safe_args, "blocked", str(exc), started)
            return {"ok": False, "error": f"Bloqueado pela política de segurança: {exc}"}
        except Exception as exc:  # erro real da ferramenta: reporta à IA
            log.exception("Falha na ferramenta %s", name)
            await self._audit(ctx, spec, safe_args, "error", repr(exc), started)
            return {"ok": False, "error": f"Erro ao executar {name}: {exc}"}

        await self._audit(ctx, spec, safe_args, "ok", _short(result), started)
        return {"ok": True, "data": result}

    async def _audit(self, ctx: ToolContext, spec: ToolSpec, args: Any, status: str, summary: str, started: float) -> None:
        if ctx.audit is None:
            return
        entry = {
            "tool": spec.name,
            "agent": spec.agent,
            "level": spec.level.value,
            "arguments": redact(args),
            "status": status,
            "result_summary": redact(summary)[:1000],
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "conversation_id": ctx.conversation_id,
        }
        try:
            maybe = ctx.audit(entry)
            if inspect.isawaitable(maybe):
                await maybe
        except Exception:  # auditoria nunca deve derrubar a execução
            log.exception("Falha ao registrar auditoria")


def _short(result: Any) -> str:
    try:
        text = json.dumps(result, ensure_ascii=False, default=str)
    except Exception:
        text = str(result)
    return text[:500]


registry = ToolRegistry()
