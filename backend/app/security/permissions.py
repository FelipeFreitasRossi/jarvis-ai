"""Níveis de permissão e gerenciamento de confirmações do usuário.

Níveis:
  SAFE        – consultas e operações não destrutivas. Execução direta.
  CONTROLLED  – abrir programas, criar arquivos, automações autorizadas.
                Execução direta se a ferramenta estiver habilitada.
  SENSITIVE   – exclusões, envios, alterações importantes, comandos
                administrativos. SEMPRE exigem confirmação explícita.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PermissionLevel(str, Enum):
    SAFE = "safe"
    CONTROLLED = "controlled"
    SENSITIVE = "sensitive"

    @property
    def requires_confirmation(self) -> bool:
        return self is PermissionLevel.SENSITIVE


@dataclass
class PendingConfirmation:
    id: str
    tool: str
    summary: str
    arguments: dict[str, Any]
    level: PermissionLevel
    created_at: float = field(default_factory=time.time)
    future: asyncio.Future | None = None

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tool": self.tool,
            "summary": self.summary,
            "arguments": self.arguments,
            "level": self.level.value,
            "created_at": self.created_at,
        }


class ConfirmationManager:
    """Mantém confirmações pendentes até o usuário aprovar ou negar.

    Uma confirmação que expira é tratada como NEGADA — nunca como aprovada.
    """

    def __init__(self, timeout_seconds: float = 90):
        self.timeout_seconds = timeout_seconds
        self._pending: dict[str, PendingConfirmation] = {}

    def pending(self) -> list[dict[str, Any]]:
        return [p.public() for p in self._pending.values()]

    async def request(
        self,
        tool: str,
        summary: str,
        arguments: dict[str, Any],
        level: PermissionLevel,
        notify,
    ) -> bool:
        loop = asyncio.get_running_loop()
        pc = PendingConfirmation(
            id=uuid.uuid4().hex,
            tool=tool,
            summary=summary,
            arguments=arguments,
            level=level,
            future=loop.create_future(),
        )
        self._pending[pc.id] = pc
        try:
            await notify(pc.public())
            return bool(await asyncio.wait_for(pc.future, timeout=self.timeout_seconds))
        except asyncio.TimeoutError:
            return False
        finally:
            self._pending.pop(pc.id, None)

    def resolve(self, confirmation_id: str, approved: bool) -> bool:
        pc = self._pending.get(confirmation_id)
        if pc is None or pc.future is None or pc.future.done():
            return False
        pc.future.set_result(bool(approved))
        return True
