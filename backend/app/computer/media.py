"""Controle de mídia, volume, área de trabalho, bloqueio e energia no Windows.

Usa as teclas de mídia do próprio Windows (as mesmas do teclado), por isso
funciona com Spotify, YouTube, players de vídeo etc., sem nenhuma API paga.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

IS_WINDOWS = sys.platform == "win32"

VK = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
    "mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
}
_KEYUP = 0x0002
_VK_LWIN = 0x5B


class NotSupported(RuntimeError):
    pass


def _user32():
    if not IS_WINDOWS:
        raise NotSupported("Este recurso funciona apenas no Windows.")
    return ctypes.windll.user32  # type: ignore[attr-defined]


def _press(vk: int, times: int = 1, delay: float = 0.01) -> None:
    u = _user32()
    for _ in range(max(1, times)):
        u.keybd_event(vk, 0, 0, 0)
        u.keybd_event(vk, 0, _KEYUP, 0)
        time.sleep(delay)


def media(action: str, steps: int = 1) -> dict[str, Any]:
    if action not in VK:
        raise ValueError(f"Ação de mídia desconhecida: {action}")
    # Cada passo de volume do Windows vale 2%.
    _press(VK[action], steps if action.startswith("volume") else 1)
    return {"done": True, "action": action, "steps": steps}


def set_volume(level: int) -> dict[str, Any]:
    level = max(0, min(100, int(level)))
    _press(VK["volume_down"], 50)             # zera
    if level:
        _press(VK["volume_up"], round(level / 2))
    return {"done": True, "level": level}


def show_desktop() -> dict[str, Any]:
    u = _user32()
    u.keybd_event(_VK_LWIN, 0, 0, 0)
    u.keybd_event(0x44, 0, 0, 0)              # D
    u.keybd_event(0x44, 0, _KEYUP, 0)
    u.keybd_event(_VK_LWIN, 0, _KEYUP, 0)
    return {"done": True}


def lock_screen() -> dict[str, Any]:
    ok = bool(_user32().LockWorkStation())
    return {"done": ok}


def power(action: str, delay_seconds: int = 30) -> dict[str, Any]:
    """Desligar/reiniciar com atraso (pode ser cancelado) ou cancelar. Comandos fixos do Windows."""
    if not IS_WINDOWS:
        raise NotSupported("Este recurso funciona apenas no Windows.")
    delay = max(10, min(600, int(delay_seconds)))
    args = {
        "shutdown": ["shutdown", "/s", "/t", str(delay)],
        "restart": ["shutdown", "/r", "/t", str(delay)],
        "cancel": ["shutdown", "/a"],
    }.get(action)
    if args is None:
        raise ValueError("Ação de energia desconhecida.")
    proc = subprocess.run(args, capture_output=True, text=True, timeout=10,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"done": proc.returncode == 0, "action": action, "delay_seconds": delay if action != "cancel" else 0,
            "detail": (proc.stderr or proc.stdout or "").strip()[:200]}


# Pastas do usuário que podem ser abertas no Explorador (somente visualização).
KNOWN_FOLDERS = {
    "downloads": ["Downloads"],
    "documentos": ["Documents", "Documentos"],
    "area de trabalho": ["Desktop", "Área de Trabalho"],
    "desktop": ["Desktop"],
    "imagens": ["Pictures", "Imagens"],
    "fotos": ["Pictures", "Imagens"],
    "musicas": ["Music", "Músicas"],
    "videos": ["Videos", "Vídeos"],
}


def known_folder(name: str) -> Path | None:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    one = os.environ.get("OneDrive")
    for sub in KNOWN_FOLDERS.get(name, []):
        for base in ([Path(one)] if one else []) + [home]:
            p = base / sub
            if p.is_dir():
                return p
    return None
