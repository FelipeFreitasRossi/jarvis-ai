"""Download pelo terminal (usado pelo install.bat), com barra de progresso e retomada.

Uso:
    python -m app.cli_download runtime
    python -m app.cli_download model qwen2.5-3b
    python -m app.cli_download voice faber
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from app.core.config import DATA_DIR
from app.core.downloader import download


def _progress(state: dict, stop: threading.Event) -> None:
    while not stop.is_set():
        total, done = state.get("total") or 0, state.get("done") or 0
        if total:
            pct = done / total
            bar = "#" * int(pct * 30)
            msg = f"\r  [{bar:<30}] {pct * 100:5.1f}%  {done / 1e6:7.1f}/{total / 1e6:.1f} MB"
            if state.get("attempt", 1) > 1:
                msg += f"  (tentativa {state['attempt']})"
            sys.stdout.write(msg)
            sys.stdout.flush()
        stop.wait(0.5)


def main(argv: list[str]) -> int:
    import logging

    logging.basicConfig(level=logging.ERROR)  # as novas tentativas já aparecem na barra de progresso
    if argv == ["runtime"]:
        from app.ai.llama_server import LlamaServer

        srv = LlamaServer(DATA_DIR / "llama")
        if srv.exe is not None:
            print(f"  OK  motor de IA já instalado ({srv.exe.parent.name})")
            return 0
        print("  Baixando o motor de IA oficial do llama.cpp (compatível com qualquer processador)")
        state: dict = {}
        stop = threading.Event()
        t = threading.Thread(target=_progress, args=(state, stop), daemon=True)
        t.start()
        try:
            exe = srv.install(state)
        except Exception as exc:
            stop.set()
            t.join()
            print(f"\n  XX  {exc}")
            return 1
        stop.set()
        t.join()
        print(f"\n  OK  motor de IA pronto ({state.get('version', '')})")
        return 0
    if len(argv) != 2 or argv[0] not in ("model", "voice"):
        print(__doc__)
        return 2
    kind, ident = argv
    if kind == "model":
        from app.ai.local_llm import MODELS

        info = next((m for m in MODELS if m["id"] == ident), None)
        if info is None:
            print(f"Modelo desconhecido: {ident}")
            return 2
        jobs = [(info["url"], DATA_DIR / "models" / info["file"], 100_000_000)]
    else:
        from app.voice.tts import LOCAL_VOICES, PIPER_BASE_URL

        if ident not in {v["id"] for v in LOCAL_VOICES}:
            print(f"Voz desconhecida: {ident}")
            return 2
        name = f"pt_BR-{ident}-medium.onnx"
        base = f"{PIPER_BASE_URL}/{ident}/medium/{name}"
        jobs = [(base + ".json", DATA_DIR / "voices" / (name + ".json"), 100), (base, DATA_DIR / "voices" / name, 1_000_000)]

    for url, dest, min_size in jobs:
        if dest.is_file() and dest.stat().st_size >= min_size:
            print(f"  OK  {dest.name} já existe")
            continue
        print(f"  Baixando {dest.name} (continua de onde parou se a conexão cair)")
        state: dict = {}
        stop = threading.Event()
        t = threading.Thread(target=_progress, args=(state, stop), daemon=True)
        t.start()
        try:
            download(url, dest, state, min_size)
        except Exception as exc:
            stop.set()
            t.join()
            print(f"\n  XX  {exc}")
            return 1
        stop.set()
        t.join()
        print(f"\n  OK  {dest.name} pronto")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
