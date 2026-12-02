"""Operações no Windows: abrir aplicativos, listar e controlar janelas.

Usa pywin32 quando disponível. Em outros sistemas as funções informam
claramente que o recurso é exclusivo do Windows.
"""
from __future__ import annotations

import os
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any

import psutil

from app.computer.apps import AppEntry, normalize

IS_WINDOWS = sys.platform == "win32"

# Processos que o JARVIS nunca fecha.
PROTECTED = {
    "system", "idle", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
    "lsass.exe", "svchost.exe", "dwm.exe", "fontdrvhost.exe", "explorer.exe", "msmpeng.exe",
    "securityhealthservice.exe", "sihost.exe", "ctfmon.exe", "audiodg.exe", "conhost.exe",
}


class NotSupported(RuntimeError):
    pass


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise NotSupported("Este recurso funciona apenas no Windows.")


def _own_pids() -> set[int]:
    pids = {os.getpid()}
    try:
        for p in psutil.Process().parents():
            pids.add(p.pid)
    except psutil.Error:
        pass
    return pids


# ------------------------------------------------------------------ abrir
def shortcut_target(path: str) -> str | None:
    """Executável real por trás de um .lnk (requer pywin32)."""
    if not path.lower().endswith(".lnk"):
        return None
    try:
        import win32com.client  # type: ignore

        shell = win32com.client.Dispatch("WScript.Shell")
        target = shell.CreateShortCut(path).TargetPath
        return target or None
    except Exception:
        return None


def launch(entry: AppEntry, verify_seconds: float = 6.0) -> dict[str, Any]:
    _require_windows()
    target_exe = shortcut_target(entry.target) if entry.source == "start_menu" else (
        entry.target if entry.target.endswith(".exe") else None
    )
    exe_name = Path(target_exe).name.lower() if target_exe else None
    started = time.time()

    os.startfile(entry.target)  # type: ignore[attr-defined]  # sem shell, sem argumentos

    # Verifica de fato: procura um processo correspondente iniciado agora
    # (ou já em execução, no caso de apps de instância única).
    hint = normalize(entry.name).split(" ")[0]
    deadline = started + verify_seconds
    while time.time() < deadline:
        for p in psutil.process_iter(["name", "create_time"]):
            try:
                name = (p.info["name"] or "").lower()
                fresh = p.info["create_time"] >= started - 1
                if exe_name and name == exe_name:
                    return {"opened": entry.name, "verified": True, "process": name, "pid": p.pid, "new_process": fresh}
                if not exe_name and hint and len(hint) >= 3 and hint in normalize(name):
                    # Apps da Store/instância única: vale também se já estava aberto (foi trazido à frente).
                    return {"opened": entry.name, "verified": True, "process": name, "pid": p.pid, "new_process": fresh}
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        time.sleep(0.4)
    return {
        "opened": entry.name,
        "verified": False,
        "note": "O comando de abertura foi enviado, mas não identifiquei o processo. Pode estar abrindo ainda.",
    }


def open_folder(path: Path) -> dict[str, Any]:
    _require_windows()
    if not path.is_dir():
        raise FileNotFoundError(f"A pasta não existe: {path}")
    os.startfile(str(path))  # type: ignore[attr-defined]
    return {"opened": str(path), "verified": path.is_dir()}


def open_url(url: str) -> dict[str, Any]:
    if not (url.startswith("https://") or url.startswith("http://")):
        raise PermissionError("Apenas endereços http(s) podem ser abertos.")
    ok = webbrowser.open(url, new=2)
    return {"opened": url, "verified": bool(ok)}


# ----------------------------------------------------------------- janelas
def list_windows() -> list[dict[str, Any]]:
    _require_windows()
    try:
        import win32gui  # type: ignore
        import win32process  # type: ignore
    except ImportError as exc:
        raise NotSupported("pywin32 não está instalado (rode install.bat).") from exc

    own = _own_pids()
    windows: list[dict[str, Any]] = []

    def collect(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.GetParent(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd).strip()
        if not title or title in {"Program Manager", "Windows Input Experience"}:
            return True
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid in own:
            return True
        try:
            proc = psutil.Process(pid)
            name = proc.name()
            mem = round(proc.memory_info().rss / 1024 ** 2, 1)
            responding = proc.status() != psutil.STATUS_STOPPED
        except psutil.Error:
            name, mem, responding = "?", 0.0, True
        windows.append({
            "hwnd": int(hwnd), "title": title, "pid": pid, "process": name, "memory_mb": mem,
            "minimized": bool(win32gui.IsIconic(hwnd)), "responding": responding,
        })
        return True

    win32gui.EnumWindows(collect, None)
    return windows


def _match_windows(query: str) -> list[dict[str, Any]]:
    q = normalize(query)
    result = []
    for w in list_windows():
        title, proc = normalize(w["title"]), normalize(w["process"].removesuffix(".exe"))
        if q and (q in title or q in proc or proc.startswith(q)):
            result.append(w)
    return result


def window_action(query: str, action: str) -> dict[str, Any]:
    import win32con  # type: ignore
    import win32gui  # type: ignore

    matches = _match_windows(query)
    if not matches:
        return {"done": False, "reason": f"Nenhuma janela aberta corresponde a '{query}'."}
    w = matches[0]
    hwnd = w["hwnd"]
    if action == "minimize":
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    elif action == "maximize":
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    elif action == "restore":
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    elif action == "focus":
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        try:
            import win32com.client  # type: ignore

            # O Windows só permite trocar o foco após uma tecla; ALT é inofensivo.
            win32com.client.Dispatch("WScript.Shell").SendKeys("%")
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    else:
        raise ValueError(f"Ação desconhecida: {action}")
    time.sleep(0.3)
    state = {"minimized": bool(win32gui.IsIconic(hwnd)), "foreground": win32gui.GetForegroundWindow() == hwnd}
    return {"done": True, "window": w["title"], "action": action, "state": state}


def close_app(query: str) -> dict[str, Any]:
    """Fechamento gentil: pede à janela para fechar (o app pode perguntar se quer salvar)."""
    import win32con  # type: ignore
    import win32gui  # type: ignore

    # Janelas de pastas pertencem ao explorer.exe e podem ser fechadas com segurança.
    matches = [w for w in _match_windows(query) if w["process"].lower() not in PROTECTED - {"explorer.exe"}]
    if not matches:
        return {"closed": [], "reason": f"Nenhuma janela de aplicativo corresponde a '{query}'."}
    for w in matches:
        win32gui.PostMessage(w["hwnd"], win32con.WM_CLOSE, 0, 0)
    time.sleep(1.5)
    still = {w["hwnd"] for w in list_windows()}
    return {
        "requested": [w["title"] for w in matches],
        "closed": [w["title"] for w in matches if w["hwnd"] not in still],
        "still_open": [w["title"] for w in matches if w["hwnd"] in still],
        "hint": "Janelas que continuam abertas podem estar pedindo para salvar, ou travadas (use o fechamento forçado).",
    }


def force_close(query: str) -> dict[str, Any]:
    """Encerra o processo à força. Nível SENSÍVEL: dados não salvos são perdidos."""
    q = normalize(query)
    own = _own_pids()
    targets = []
    for p in psutil.process_iter(["name"]):
        name = (p.info["name"] or "").lower()
        if p.pid in own or name in PROTECTED or not name:
            continue
        if q and (normalize(name.removesuffix(".exe")) == q or normalize(name).startswith(q)):
            targets.append(p)
    if not targets:
        return {"killed": [], "reason": f"Nenhum processo corresponde a '{query}'."}
    for p in targets:
        try:
            p.terminate()
        except psutil.Error:
            pass
    gone, alive = psutil.wait_procs(targets, timeout=3)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    gone2, alive2 = psutil.wait_procs(alive, timeout=2)
    return {"killed": len(gone) + len(gone2), "remaining": [p.pid for p in alive2]}
