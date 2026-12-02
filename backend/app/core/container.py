"""Instâncias compartilhadas da aplicação (injeção simples de dependências)."""
from __future__ import annotations

from dataclasses import dataclass

from app.ai.engine import JarvisEngine
from app.ai.tools import ToolRegistry, registry
from app.core.config import Settings, get_settings
from app.core.events import EventBus
from app.security.paths import PathGuard
from app.security.permissions import ConfirmationManager
from app.automation.reminders import ReminderService
from app.voice.tts import PiperEngine, TTSService


@dataclass
class Container:
    settings: Settings
    bus: EventBus
    registry: ToolRegistry
    confirmations: ConfirmationManager
    paths: PathGuard
    engine: JarvisEngine
    tts: TTSService
    reminders: ReminderService


_container: Container | None = None


def build_container() -> Container:
    global _container
    # Importar os módulos de ferramentas registra-as no registry global.
    import app.automation.tools  # noqa: F401
    import app.computer.media_tools  # noqa: F401
    import app.computer.tools  # noqa: F401
    import app.monitoring.tools  # noqa: F401

    settings = get_settings()
    bus = EventBus()
    confirmations = ConfirmationManager(settings.confirmation_timeout_seconds)
    engine = JarvisEngine(settings, registry, bus, confirmations)
    from pathlib import Path

    from app.core.config import DATA_DIR

    piper = PiperEngine(
        DATA_DIR / "voices",
        default_voice=settings.piper_voice,
        custom_model=Path(settings.piper_model) if settings.piper_model else None,
    )
    tts = TTSService(piper=piper, engine=settings.tts_engine)  # type: ignore[arg-type]
    reminders = ReminderService(DATA_DIR / "reminders.json", notify=lambda p: bus.publish("notification", p))
    _container = Container(settings, bus, registry, confirmations, PathGuard(settings.allowed_dirs), engine, tts, reminders)
    return _container


def get_container() -> Container:
    if _container is None:
        return build_container()
    return _container
