"""Lembretes, timers e alarmes.

Ficam salvos em data/reminders.json (sobrevivem a reinícios). Na hora certa,
o JARVIS publica um evento "notification": a interface mostra e fala o aviso.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Awaitable, Callable

log = logging.getLogger(__name__)

Notify = Callable[[dict], Awaitable[None]]


@dataclass
class Reminder:
    id: str
    text: str
    due: float           # epoch (segundos)
    kind: str = "lembrete"   # lembrete | timer | alarme
    created: float = 0.0


class ReminderService:
    def __init__(self, path: Path, notify: Notify | None = None):
        self.path = path
        self.notify = notify
        self._items: dict[str, Reminder] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._load()

    # ---------------------------------------------------------- persistência
    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            for d in data:
                r = Reminder(**d)
                self._items[r.id] = r
        except FileNotFoundError:
            pass
        except Exception as exc:
            log.warning("Lembretes corrompidos, ignorando: %s", exc)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(r) for r in self._items.values()], ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    # ---------------------------------------------------------- agenda
    def start(self) -> None:
        """Agenda os lembretes salvos (chamar com o loop em execução)."""
        for r in list(self._items.values()):
            self._schedule(r)

    def _schedule(self, r: Reminder) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        old = self._tasks.pop(r.id, None)
        if old:
            old.cancel()
        self._tasks[r.id] = loop.create_task(self._wait_and_fire(r))

    async def _wait_and_fire(self, r: Reminder) -> None:
        try:
            await asyncio.sleep(max(0.0, r.due - time.time()))
        except asyncio.CancelledError:
            return
        self._items.pop(r.id, None)
        self._tasks.pop(r.id, None)
        self._save()
        late = time.time() - r.due > 60
        if r.kind == "timer":
            message = f"O seu timer terminou{': ' + r.text if r.text else ''}."
        elif r.kind == "alarme":
            message = f"Alarme{': ' + r.text if r.text else ''}."
        else:
            message = f"Lembrete: {r.text}." if r.text else "Lembrete."
        if late:
            message += " Desculpe o atraso, eu estava desligado na hora marcada."
        if self.notify:
            try:
                await self.notify({"id": r.id, "kind": r.kind, "text": r.text, "message": message})
            except Exception:
                log.exception("Falha ao notificar lembrete")

    def add(self, text: str, seconds: float | None = None, at: float | None = None, kind: str = "lembrete") -> Reminder:
        due = at if at is not None else time.time() + float(seconds or 0)
        r = Reminder(id=uuid.uuid4().hex[:10], text=text.strip()[:200], due=due, kind=kind, created=time.time())
        self._items[r.id] = r
        self._save()
        self._schedule(r)
        return r

    def list(self) -> list[dict]:
        return [
            {**asdict(r), "in_seconds": max(0, round(r.due - time.time()))}
            for r in sorted(self._items.values(), key=lambda x: x.due)
        ]

    def cancel(self, reminder_id: str | None = None) -> int:
        """Cancela um lembrete pelo id ou, sem id, o próximo a disparar."""
        if reminder_id is None:
            upcoming = sorted(self._items.values(), key=lambda x: x.due)
            if not upcoming:
                return 0
            reminder_id = upcoming[0].id
        r = self._items.pop(reminder_id, None)
        task = self._tasks.pop(reminder_id, None)
        if task:
            task.cancel()
        if r:
            self._save()
        return 1 if r else 0

    def cancel_all(self) -> int:
        n = len(self._items)
        for rid in list(self._items):
            self.cancel(rid)
        return n
