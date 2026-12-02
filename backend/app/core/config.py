"""Configuração central do JARVIS.

Lê variáveis do arquivo `.env` (nunca versionado) e do ambiente. Os valores
sensíveis (API keys) ficam apenas em memória e nunca são enviados ao frontend
nem escritos em logs — veja `app.security.redact`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

try:  # python-dotenv é opcional em tempo de import (testes sem dependências)
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None  # type: ignore[assignment]

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent
DATA_DIR = PROJECT_DIR / "data"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "sim", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_list(name: str) -> list[str]:
    raw = os.getenv(name, "")
    # Separador ";" porque caminhos do Windows contêm ":".
    return [item.strip() for item in raw.split(";") if item.strip()]


def _default_allowed_dirs() -> list[str]:
    home = Path.home()
    candidates = [home / "Desktop", home / "Documents", home / "Downloads", home / "Projetos"]
    return [str(p) for p in candidates]


@dataclass(frozen=True)
class Settings:
    # IA
    # "embedded" = IA embutida no backend (gratuita, sem programas externos)
    # "openai"   = API da OpenAI ou servidor compatível (OPENAI_BASE_URL)
    ai_provider: str = "embedded"
    local_model: str = "qwen2.5-3b"
    llm_ctx: int = 8192
    llm_threads: int = 0
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = ""
    ai_max_steps: int = 8
    ai_history_messages: int = 20
    ai_timeout_seconds: int = 180

    # Servidor
    host: str = "127.0.0.1"
    port: int = 8765
    frontend_origin: str = "http://localhost:5173"

    # Persistência
    database_url: str = ""

    # Segurança
    allowed_dirs: list[str] = field(default_factory=list)
    tool_timeout_seconds: int = 30
    confirmation_timeout_seconds: int = 90

    # Aplicativos e voz
    blocked_apps: list[str] = field(default_factory=list)
    tts_voice: str = "pt-BR-AntonioNeural"
    tts_rate: int = 0
    tts_pitch: int = 0
    tts_engine: str = "auto"
    piper_model: str = ""
    piper_voice: str = "faber"

    # Monitoramento
    metrics_interval_seconds: float = 2.0

    # Idioma / persona
    language: str = "pt-BR"

    @property
    def embedded_ai(self) -> bool:
        return self.ai_provider == "embedded"

    @property
    def ai_available(self) -> bool:
        """Configuração do provedor externo (a IA embutida é verificada pelo motor)."""
        if self.embedded_ai:
            return True
        return bool(self.openai_api_key or self.openai_base_url)

    @property
    def ai_is_local(self) -> bool:
        return not self.embedded_ai and bool(self.openai_base_url) and not self.openai_api_key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    if load_dotenv is not None:
        load_dotenv(BACKEND_DIR / ".env", override=False)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    default_db = f"sqlite:///{(DATA_DIR / 'jarvis.db').as_posix()}"

    allowed = _env_list("JARVIS_ALLOWED_DIRS") or _default_allowed_dirs()

    provider = os.getenv("JARVIS_AI_PROVIDER", "").strip().lower() or "embedded"
    return Settings(
        ai_provider=provider if provider in {"embedded", "openai"} else "embedded",
        local_model=os.getenv("JARVIS_LOCAL_MODEL", "").strip().lower() or "qwen2.5-3b",
        llm_ctx=_env_int("JARVIS_LLM_CTX", 8192),
        llm_threads=_env_int("JARVIS_LLM_THREADS", 0),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "").strip() or "gpt-4o-mini",
        openai_base_url=os.getenv("OPENAI_BASE_URL", "").strip(),
        ai_max_steps=_env_int("JARVIS_AI_MAX_STEPS", 8),
        ai_history_messages=_env_int("JARVIS_AI_HISTORY_MESSAGES", 20),
        ai_timeout_seconds=_env_int("JARVIS_AI_TIMEOUT", 180),
        host=os.getenv("JARVIS_HOST", "").strip() or "127.0.0.1",
        port=_env_int("JARVIS_PORT", 8765),
        frontend_origin=os.getenv("JARVIS_FRONTEND_ORIGIN", "").strip() or "http://localhost:5173",
        database_url=os.getenv("JARVIS_DATABASE_URL", "").strip() or default_db,
        allowed_dirs=allowed,
        tool_timeout_seconds=_env_int("JARVIS_TOOL_TIMEOUT", 30),
        confirmation_timeout_seconds=_env_int("JARVIS_CONFIRMATION_TIMEOUT", 90),
        blocked_apps=_env_list("JARVIS_BLOCKED_APPS"),
        tts_voice=os.getenv("JARVIS_TTS_VOICE", "").strip() or "pt-BR-AntonioNeural",
        tts_rate=_env_int("JARVIS_TTS_RATE", 0),
        tts_pitch=_env_int("JARVIS_TTS_PITCH", 0),
        tts_engine=(os.getenv("JARVIS_TTS_ENGINE", "").strip().lower() or "auto")
        if os.getenv("JARVIS_TTS_ENGINE", "").strip().lower() in {"", "auto", "edge", "piper"} else "auto",
        piper_model=os.getenv("JARVIS_PIPER_MODEL", "").strip(),
        piper_voice=os.getenv("JARVIS_PIPER_VOICE", "").strip().lower() or "faber",
        metrics_interval_seconds=float(os.getenv("JARVIS_METRICS_INTERVAL", "").strip() or "2.0"),
        language=os.getenv("JARVIS_LANGUAGE", "pt-BR"),
    )
