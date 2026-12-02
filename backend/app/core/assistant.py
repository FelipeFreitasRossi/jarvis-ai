"""Identidade do assistente: o nome (configurável) e as palavras que o chamam.

O nome padrão é "Jarvis". Ele pode ser trocado nas Configurações da interface
(fica salvo em data/assistant.json) ou pela variável JARVIS_ASSISTANT_NAME.
"Jarvis" continua funcionando como chamado alternativo.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

from app.core.config import DATA_DIR

DEFAULT_NAME = "Jarvis"
_FILE = DATA_DIR / "assistant.json"
_NAME_OK = re.compile(r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ '\-]{1,19}$")

# Como o reconhecimento de fala costuma escrever alguns nomes em português.
_SPOKEN_VARIANTS = {
    "orion": ["orion", "orium", "oriom", "orian", "o rion", "ori on", "orio"],
    "atlas": ["atlas", "atla", "a tlas"],
    "nexus": ["nexus", "nexos", "nexo", "neksus"],
    "vega": ["vega", "vegas", "veiga"],
    "jarvis": ["jarvis", "jarves", "jarvas", "jarbas", "djarvis", "jarviz", "jervis"],
}

_state: dict = {"name": None}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text)).strip()


def get_name() -> str:
    if _state["name"]:
        return _state["name"]
    name = None
    try:
        name = json.loads(Path(_FILE).read_text(encoding="utf-8")).get("name")
    except Exception:
        pass
    name = name or os.getenv("JARVIS_ASSISTANT_NAME", "").strip() or DEFAULT_NAME
    _state["name"] = name
    return name


def set_name(name: str) -> str:
    name = re.sub(r"\s+", " ", (name or "").strip())
    if not _NAME_OK.match(name):
        raise ValueError("Use de 2 a 20 letras (sem números ou símbolos).")
    name = name[0].upper() + name[1:]
    Path(_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(_FILE).write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
    _state["name"] = name
    return name


def wake_words() -> list[str]:
    """Formas normalizadas que chamam o assistente (nome atual + variações + 'jarvis')."""
    base = _norm(get_name())
    words = {base, *(_SPOKEN_VARIANTS.get(base, [])), *_SPOKEN_VARIANTS["jarvis"]}
    return sorted((w for w in words if w), key=len, reverse=True)


def wake_regex() -> str:
    return "|".join(re.escape(w) for w in wake_words())


def strip_wake(normalized_text: str) -> str:
    """Remove o chamado do início de um texto já normalizado ("orion abre o spotify" → "abre o spotify")."""
    return re.sub(rf"^(ok |ei |hey |e ai |oi |fala )?({wake_regex()})\b\s*", "", normalized_text).strip()


def is_only_wake(normalized_text: str) -> bool:
    return bool(re.fullmatch(rf"(ok |ei |hey |oi )?({wake_regex()})", normalized_text))
