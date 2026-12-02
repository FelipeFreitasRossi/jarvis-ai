"""Autodiagnóstico: confere cada parte do JARVIS e diz como corrigir o que falhar."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.version import APP_VERSION


def _check(id_: str, label: str, status: str, detail: str, fix: str | None = None) -> dict[str, Any]:
    return {"id": id_, "label": label, "status": status, "detail": detail, "fix": fix}


async def check_ai(settings: Settings, engine=None) -> dict[str, Any]:
    if settings.embedded_ai:
        st = engine.local.status() if engine is not None else {"available": False, "package": False, "reason": "?"}
        if not st["package"]:
            return _check("ai", "Inteligência artificial", "error", "O motor de IA ainda não foi instalado.",
                          "Clique em Instalar motor no painel Inteligência artificial (gratuito, ~30 MB), ou rode install.bat.")
        if st["model"] is None:
            return _check("ai", "Inteligência artificial", "error", "O modelo de IA ainda não foi baixado.",
                          "Clique em Baixar no painel Inteligência artificial, ao lado (gratuito, 1 a 2 GB).")
        if st["reason"]:
            return _check("ai", "Inteligência artificial", "error", st["reason"],
                          "Baixe o modelo de novo ou escolha o modelo mais leve (1.5B) se faltar memória.")
        loaded = "carregado" if st["loaded"] else ("carregando…" if st["loading"] else "pronto")
        return _check("ai", "Inteligência artificial", "ok", f"IA embutida {st['model']} ({loaded}). Sem programas externos.")
    if not settings.ai_available:
        return _check("ai", "Inteligência artificial", "error", "Nenhuma IA configurada.",
                      "Rode setup_env.bat e escolha a opção 1 (IA embutida gratuita).")
    if not settings.ai_is_local:
        return _check("ai", "Inteligência artificial", "ok", f"API externa configurada ({settings.openai_model}).")
    import httpx

    base = settings.openai_base_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{base}/models")
            r.raise_for_status()
    except Exception:
        return _check("ai", "Inteligência artificial", "error", f"O servidor de IA em {base} não respondeu.",
                      "Rode setup_env.bat e escolha a opção 1 (IA embutida, sem programas externos).")
    return _check("ai", "Inteligência artificial", "ok", f"Servidor compatível respondendo ({settings.openai_model}).")


async def check_online_voice(tts_service, deep: bool) -> dict[str, Any]:
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        return _check("voice_online", "Voz neural online", "error", "Pacote edge-tts não instalado.", "Rode install.bat de novo.")
    if deep:
        from app.voice.tts import _edge, format_pitch, format_rate

        try:
            await asyncio.wait_for(_edge("Ok.", "pt-BR-AntonioNeural", format_rate(0), format_pitch(0)), timeout=10)
            tts_service.edge_failures = 0
            tts_service.edge_cooldown_until = 0
            return _check("voice_online", "Voz neural online", "ok", "Serviço respondendo.")
        except Exception as exc:
            return _check("voice_online", "Voz neural online", "warn",
                          f"O serviço online não respondeu agora ({str(exc)[:120]}).",
                          "Sem problema se a voz local estiver pronta: o JARVIS usa ela automaticamente. "
                          "Se persistir, rode: backend\\.venv\\Scripts\\python -m pip install -U edge-tts")
    st = tts_service.status()
    if st["edge"]["cooling_down"]:
        return _check("voice_online", "Voz neural online", "warn", "O serviço limitou o uso há pouco; usando a voz local.",
                      "Aguarde alguns minutos. Nada precisa ser feito.")
    return _check("voice_online", "Voz neural online", "ok", "Pronta (clique em Verificar de novo para testar a conexão).")


def check_local_voice(tts_service) -> dict[str, Any]:
    st = tts_service.piper.status()
    if st["available"]:
        return _check("voice_local", "Voz neural local (Piper)", "ok", f"Vozes baixadas: {', '.join(st['installed'])}.")
    fix = "Rode install.bat de novo." if not st["package"] else "Clique em Baixar ao lado de uma voz local, logo abaixo."
    return _check("voice_local", "Voz neural local (Piper)", "warn", st["reason"] or "Indisponível.", fix)


def check_windows() -> dict[str, Any]:
    if sys.platform != "win32":
        return _check("windows", "Controle do Windows", "warn", "Este computador não é Windows; abrir apps fica desativado.")
    try:
        import win32gui  # noqa: F401
    except ImportError:
        return _check("windows", "Controle do Windows", "error", "pywin32 não está instalado.", "Rode install.bat de novo.")
    return _check("windows", "Controle do Windows", "ok", "Aplicativos e janelas disponíveis.")


def check_dirs(paths) -> dict[str, Any]:
    dirs = [Path(p) for p in paths.allowed_dirs]
    existing = [d for d in dirs if d.is_dir()]
    if not existing:
        return _check("dirs", "Diretórios permitidos", "warn", "Nenhum diretório permitido existe neste PC.",
                      "Rode setup_env.bat e informe pastas como C:\\Users\\SeuNome\\Desktop.")
    missing = [d.name for d in dirs if not d.is_dir()]
    detail = f"{len(existing)} pasta(s) acessível(is)." + (f" Ignorando inexistentes: {', '.join(missing)}." if missing else "")
    return _check("dirs", "Diretórios permitidos", "ok", detail)


async def run(container, deep: bool = False) -> dict[str, Any]:
    ai, online = await asyncio.gather(check_ai(container.settings, getattr(container, "engine", None)), check_online_voice(container.tts, deep))
    local = check_local_voice(container.tts)
    checks = [
        _check("backend", "Backend", "ok", f"Versão {APP_VERSION} em execução."),
        ai,
        online,
        local,
        check_windows(),
        check_dirs(container.paths),
    ]
    # Se nenhuma voz neural funciona, o problema vira erro: o JARVIS cairia na voz robótica.
    if online["status"] != "ok" and local["status"] != "ok":
        local["status"] = "error"
        local["detail"] += " Sem nenhuma voz neural, o JARVIS usa a voz robótica do navegador."
    return {"version": APP_VERSION, "checks": checks}
