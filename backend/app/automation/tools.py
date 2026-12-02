"""Ferramentas de lembretes, timers e alarmes."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.ai.tools import registry
from app.security.permissions import PermissionLevel


def _service():
    from app.core.container import get_container

    return get_container().reminders


class ReminderArgs(BaseModel):
    text: str = Field("", max_length=200, description="Do que lembrar (vazio para timer)")
    in_seconds: int = Field(ge=5, le=7 * 24 * 3600, description="Daqui a quantos segundos")
    kind: str = Field("lembrete", pattern="^(lembrete|timer|alarme)$")


@registry.tool(
    name="set_reminder",
    description="Cria um lembrete, timer ou alarme. O assistente avisa falando na hora.",
    level=PermissionLevel.SAFE,
    agent="core",
    args=ReminderArgs,
)
def set_reminder(args: ReminderArgs):
    r = _service().add(args.text, seconds=args.in_seconds, kind=args.kind)
    return {"id": r.id, "due": datetime.fromtimestamp(r.due).strftime("%H:%M:%S"), "kind": r.kind, "text": r.text}


@registry.tool(name="list_reminders", description="Lista lembretes, timers e alarmes pendentes.", agent="core")
def list_reminders(_args):
    return _service().list()


class CancelArgs(BaseModel):
    all: bool = False


@registry.tool(
    name="cancel_reminder",
    description="Cancela o próximo lembrete/timer, ou todos se all=true.",
    level=PermissionLevel.SAFE,
    agent="core",
    args=CancelArgs,
)
def cancel_reminder(args: CancelArgs):
    svc = _service()
    return {"cancelled": svc.cancel_all() if args.all else svc.cancel()}
