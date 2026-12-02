"""Índice de aplicativos instalados (atalhos do Menu Iniciar) e busca por nome.

Somente itens deste índice podem ser abertos: a IA nunca passa um comando
livre para o sistema. Terminais, editores de registro e desinstaladores são
excluídos de propósito.
"""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

SHORTCUT_EXT = {".lnk", ".url", ".appref-ms"}

# Nunca abertos pela IA (shells, administração do sistema, desinstaladores).
BLOCKED_PATTERNS = [
    r"uninstall", r"desinstal", r"\bcmd\b", r"prompt de comando", r"command prompt", r"powershell",
    r"windows terminal", r"\bterminal\b", r"regedit", r"editor do registro", r"registry",
    r"group policy", r"politica de grupo", r"bash", r"wsl", r"\bdiskpart\b", r"recovery", r"recuperacao",
]

# Programas nativos que normalmente não aparecem como atalho.
BUILTINS: dict[str, str] = {
    "Bloco de Notas": "notepad.exe",
    "Calculadora": "calc.exe",
    "Explorador de Arquivos": "explorer.exe",
    "Paint": "mspaint.exe",
    "Configurações do Windows": "ms-settings:",
    "Gerenciador de Tarefas": "taskmgr.exe",
}

# Como o reconhecimento de fala costuma escrever nomes estrangeiros.
SPOKEN_FIXES: dict[str, str] = {
    "espotifai": "spotify", "spotifai": "spotify", "spot fai": "spotify", "espotify": "spotify", "spotfy": "spotify",
    "crome": "chrome", "cromo": "chrome", "crom": "chrome", "google crome": "chrome", "google chrome": "chrome",
    "zap": "whatsapp", "zap zap": "whatsapp", "zapzap": "whatsapp", "whats": "whatsapp", "uatsap": "whatsapp", "whatsapp web": "whatsapp",
    "vs code": "vscode", "vs cold": "vscode", "visual code": "vscode", "visual studio code": "vscode", "vscode": "vscode",
    "discorde": "discord", "disco": "discord", "netflics": "netflix", "netiflix": "netflix",
    "istim": "steam", "estim": "steam", "estime": "steam", "obs studio": "obs", "o b s": "obs",
    "edge": "edge", "microsoft edge": "edge", "bloco de nota": "bloco de notas", "calculador": "calculadora",
    "paint": "paint", "word": "word", "excel": "excel", "power point": "powerpoint",
}

# Apelidos comuns em português → nome do atalho.
ALIASES: dict[str, list[str]] = {
    "chrome": ["Google Chrome"],
    "google": ["Google Chrome"],
    "navegador": ["Google Chrome", "Microsoft Edge", "Firefox"],
    "edge": ["Microsoft Edge"],
    "vscode": ["Visual Studio Code"],
    "vs code": ["Visual Studio Code"],
    "code": ["Visual Studio Code"],
    "visual studio": ["Visual Studio 2022", "Visual Studio Code"],
    "word": ["Word"],
    "excel": ["Excel"],
    "powerpoint": ["PowerPoint"],
    "spotify": ["Spotify"],
    "discord": ["Discord"],
    "whatsapp": ["WhatsApp"],
    "steam": ["Steam"],
    "netflix": ["Netflix"],
    "obs": ["OBS Studio"],
    "telegram": ["Telegram", "Telegram Desktop"],
    "calculadora": ["Calculadora"],
    "bloco de notas": ["Bloco de Notas"],
    "notepad": ["Bloco de Notas"],
    "explorador": ["Explorador de Arquivos"],
    "explorer": ["Explorador de Arquivos"],
    "arquivos": ["Explorador de Arquivos"],
    "configuracoes": ["Configurações do Windows"],
    "gerenciador de tarefas": ["Gerenciador de Tarefas"],
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def spoken_fix(query: str) -> str:
    """Corrige grafias típicas do reconhecimento de fala (ex.: 'espotifai' → 'spotify')."""
    q = normalize(query)
    return SPOKEN_FIXES.get(q, q)


def load_store_apps(timeout: float = 15) -> list[tuple[str, str]]:
    """Apps do Menu Iniciar, incluindo os da Microsoft Store (Spotify, WhatsApp, Netflix…).

    Usa o comando fixo Get-StartApps do Windows (nenhum texto da IA é executado).
    Retorna pares (nome, AppID). Em outros sistemas, lista vazia.
    """
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
            capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        data = json.loads(out.stdout.decode("utf-8", "ignore") or "[]")
    except Exception as exc:
        log.warning("Não foi possível listar os apps da Store: %s", exc)
        return []
    if isinstance(data, dict):
        data = [data]
    return [(d.get("Name", ""), d.get("AppID", "")) for d in data if d.get("Name") and d.get("AppID")]


def is_blocked(name: str, extra: list[str] | None = None) -> bool:
    n = normalize(name)
    patterns = BLOCKED_PATTERNS + [re.escape(normalize(e)) for e in (extra or []) if e.strip()]
    return any(re.search(p, n) for p in patterns)


@dataclass(frozen=True)
class AppEntry:
    id: str
    name: str
    target: str          # caminho do atalho ou executável/URI nativo
    source: str          # "start_menu" | "store" | "builtin"

    def public(self) -> dict[str, str]:
        return {"id": self.id, "name": self.name, "source": self.source}


def default_roots() -> list[Path]:
    roots = []
    for env in ("ProgramData", "APPDATA"):
        base = os.environ.get(env)
        if base:
            roots.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return roots


class AppIndex:
    def __init__(self, roots: list[Path] | None = None, blocked: list[str] | None = None,
                 include_builtins: bool = True, ttl_seconds: float = 300,
                 store_loader: Callable[[], list[tuple[str, str]]] | None = None):
        self.roots = roots if roots is not None else default_roots()
        self.blocked = blocked or []
        self.include_builtins = include_builtins
        self.ttl = ttl_seconds
        self._entries: list[AppEntry] = []
        self._loaded_at = 0.0
        self.store_loader = store_loader if store_loader is not None else (load_store_apps if roots is None else (lambda: []))

    def refresh(self) -> list[AppEntry]:
        found: dict[str, AppEntry] = {}
        for root in self.roots:
            if not root.is_dir():
                continue
            for path in root.rglob("*"):
                if path.suffix.lower() not in SHORTCUT_EXT or not path.is_file():
                    continue
                name = path.stem.strip()
                if not name or is_blocked(name, self.blocked):
                    continue
                key = normalize(name)
                found.setdefault(key, AppEntry(id=key.replace(" ", "-"), name=name, target=str(path), source="start_menu"))
        # Apps da Microsoft Store e demais itens do Menu Iniciar sem atalho .lnk
        for name, app_id in self.store_loader():
            name = name.strip()
            if not name or is_blocked(name, self.blocked) or is_blocked(app_id, self.blocked):
                continue
            key = normalize(name)
            found.setdefault(key, AppEntry(id=key.replace(" ", "-"), name=name, target=f"shell:AppsFolder\\{app_id}", source="store"))
        if self.include_builtins:
            for name, target in BUILTINS.items():
                key = normalize(name)
                if not is_blocked(name, self.blocked):
                    found.setdefault(key, AppEntry(id=key.replace(" ", "-"), name=name, target=target, source="builtin"))
        self._entries = sorted(found.values(), key=lambda e: e.name.lower())
        self._loaded_at = time.time()
        return self._entries

    def entries(self) -> list[AppEntry]:
        if not self._entries or time.time() - self._loaded_at > self.ttl:
            self.refresh()
        return self._entries

    def get(self, app_id: str) -> AppEntry | None:
        return next((e for e in self.entries() if e.id == app_id), None)

    def search(self, query: str, limit: int = 20) -> list[AppEntry]:
        q = spoken_fix(query)
        entries = self.entries()
        if not q:
            return entries[:limit]
        scored = [(s, e) for e in entries if (s := self._score(q, e)) > 0]
        scored.sort(key=lambda x: (-x[0], x[1].name.lower()))
        return [e for _, e in scored[:limit]]

    def find(self, query: str) -> tuple[AppEntry | None, list[AppEntry]]:
        """Melhor correspondência e alternativas (para pedir esclarecimento)."""
        results = self.search(query, limit=6)
        if not results:
            return None, []
        q = spoken_fix(query)
        best = results[0]
        best_score = self._score(q, best)
        second = self._score(q, results[1]) if len(results) > 1 else 0
        # Nome claro, ou aproximação (erro de digitação/fala) que se destaca das demais.
        if best_score >= 70 or (best_score >= 50 and best_score - second >= 12):
            return best, results[1:]
        return None, results

    @staticmethod
    def _score(q: str, e: AppEntry) -> float:
        n = normalize(e.name)
        for rank, alias_name in enumerate(ALIASES.get(q, [])):
            an = normalize(alias_name)
            if n == an or n.startswith(an + " "):
                return 100 - rank
        if q == n:
            return 98
        if n.startswith(q):
            return 90 - min(len(n) - len(q), 15) * 0.5
        if re.search(rf"\b{re.escape(q)}\b", n):
            return 80
        if q in n:
            return 72
        ratio = difflib.SequenceMatcher(None, q, n).ratio()
        return ratio * 70 if ratio > 0.55 else 0
