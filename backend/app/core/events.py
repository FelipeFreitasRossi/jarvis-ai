"""Barramento de eventos para difundir estado em tempo real via WebSocket."""
from __future__ import annotations

import asyncio
import logging
from enum import Enum
from typing import Any, Awaitable, Callable

log = logging.getLogger(__name__)

Subscriber = Callable[[dict[str, Any]], Awaitable[None]]


class AssistantState(str, Enum):
    ONLINE = "online"          # ocioso e pronto
    LISTENING = "listening"
    THINKING = "thinking"
    EXECUTING = "executing"
    SPEAKING = "speaking"
    ERROR = "error"
    OFFLINE = "offline"


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[Subscriber] = set()
        self._state: AssistantState = AssistantState.ONLINE
        self._lock = asyncio.Lock()

    @property
    def state(self) -> AssistantState:
        return self._state

    def subscribe(self, fn: Subscriber) -> None:
        self._subscribers.add(fn)

    def unsubscribe(self, fn: Subscriber) -> None:
        self._subscribers.discard(fn)

    async def publish(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        message = {"type": event_type, "payload": payload or {}}
        dead: list[Subscriber] = []
        for sub in list(self._subscribers):
            try:
                await sub(message)
            except Exception as exc:  # conexão fechada etc.
                log.debug("Removendo assinante com falha: %s", exc)
                dead.append(sub)
        for d in dead:
            self._subscribers.discard(d)

    async def set_state(self, state: AssistantState, detail: str = "") -> None:
        self._state = state
        await self.publish("state", {"state": state.value, "detail": detail})
