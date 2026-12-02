"""Motor de IA local: o servidor oficial do llama.cpp, gerenciado pelo JARVIS.

O pacote oficial para Windows (llama-*-bin-win-cpu-x64.zip) traz versões do
motor para vários tipos de processador e escolhe sozinho a compatível com o
seu (sem o erro 0xc000001d "instrução ilegal"). O JARVIS baixa esse pacote do
repositório oficial (github.com/ggml-org/llama.cpp, licença MIT), inicia o
servidor escondido em 127.0.0.1 e o encerra junto com o backend.
Nenhum programa precisa ser instalado ou aberto pelo usuário.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from app.core.downloader import USER_AGENT, download, friendly_error, ssl_context

log = logging.getLogger(__name__)

RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest"
ASSET_SUFFIX = "-bin-win-cpu-x64.zip"
EXE_NAME = "llama-server.exe" if sys.platform == "win32" else "llama-server"


def pick_asset(release: dict[str, Any]) -> tuple[str, str]:
    """Escolhe o pacote de CPU x64 para Windows na release do GitHub."""
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        if name.startswith("llama-") and name.endswith(ASSET_SUFFIX):
            return name, asset["browser_download_url"]
    raise RuntimeError("Não encontrei o pacote para Windows (CPU) na versão mais recente do llama.cpp.")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LlamaServer:
    def __init__(self, root: Path, ctx: int = 8192, threads: int | None = None,
                 command_prefix: list[str] | None = None):
        self.root = root
        self.ctx = ctx
        self.threads = threads or max(2, (os.cpu_count() or 4) // 2)
        self.command_prefix = command_prefix     # usado nos testes
        self.proc: subprocess.Popen | None = None
        self.port: int | None = None
        self.model: Path | None = None
        self.install_state: dict[str, Any] = {}

    # ------------------------------------------------------------ instalação
    @property
    def exe(self) -> Path | None:
        if not self.root.is_dir():
            return None
        return next(iter(sorted(self.root.rglob(EXE_NAME))), None)

    def installed(self) -> bool:
        return self.command_prefix is not None or self.exe is not None

    def install(self, state: dict[str, Any] | None = None) -> Path:
        state = state if state is not None else self.install_state
        state.update(state="downloading", progress=0.0, error=None)
        try:
            req = urllib.request.Request(RELEASES_API, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=30, context=ssl_context()) as resp:
                release = json.loads(resp.read().decode("utf-8"))
            name, url = pick_asset(release)
            state["version"] = release.get("tag_name")
            self.root.mkdir(parents=True, exist_ok=True)
            archive = self.root / name
            download(url, archive, state, min_size=1_000_000)
            target = self.root / "bin"
            if target.exists():
                import shutil

                shutil.rmtree(target, ignore_errors=True)
            with zipfile.ZipFile(archive) as z:
                z.extractall(target)
            archive.unlink(missing_ok=True)
            if self.exe is None:
                raise RuntimeError("O pacote baixado não contém o llama-server.")
            state.update(state="done", progress=1.0)
            return self.exe
        except Exception as exc:
            msg = str(exc) if isinstance(exc, (RuntimeError, ConnectionError)) else friendly_error(exc)
            state.update(state="error", error=msg)
            raise RuntimeError(msg) from exc

    # ------------------------------------------------------------ processo
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def kill_orphans(self) -> None:
        """Encerra servidores deixados por uma execução anterior (só os desta pasta)."""
        try:
            import psutil
        except ImportError:
            return
        root = str(self.root.resolve()).lower()
        for p in psutil.process_iter(["name", "exe"]):
            try:
                if (p.info["name"] or "").lower() == EXE_NAME.lower() and (p.info["exe"] or "").lower().startswith(root):
                    p.kill()
            except Exception:
                continue

    def start(self, model: Path, timeout: float = 300) -> None:
        if self.running() and self.model == model:
            return
        self.stop()
        if not self.installed():
            raise RuntimeError("O motor de IA ainda não foi instalado. Rode install.bat ou clique em Instalar motor.")
        self.port = _free_port()
        # 2 slots: um guarda o cache das perguntas de conversa (prompt curto) e outro o das que
        # usam ferramentas (prompt longo). O servidor escolhe o slot com o início de prompt mais parecido.
        args = ["-m", str(model), "--host", "127.0.0.1", "--port", str(self.port),
                "-c", str(self.ctx * 2), "-t", str(self.threads), "--parallel", "2"]
        cmd = (self.command_prefix or [str(self.exe)]) + args
        self.root.mkdir(parents=True, exist_ok=True)
        log_path = self.root / "llama-server.log"
        self._log = log_path.open("w", encoding="utf-8", errors="ignore")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(cmd, stdout=self._log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
        self.model = model
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                tail = self._tail(log_path)
                self.proc = None
                raise RuntimeError(f"O motor de IA fechou ao carregar o modelo. Detalhes: {tail}")
            try:
                if self._get("/health", timeout=2).get("status") == "ok":
                    log.info("Motor de IA pronto na porta %s com %s.", self.port, model.name)
                    return
            except Exception:
                pass
            time.sleep(0.5)
        self.stop()
        raise RuntimeError("O motor de IA demorou demais para carregar o modelo.")

    def stop(self) -> None:
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=10)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.proc = None
        self.model = None
        log_file = getattr(self, "_log", None)
        if log_file:
            log_file.close()
            self._log = None

    @staticmethod
    def _tail(path: Path, n: int = 400) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="ignore")[-n:].strip() or "sem detalhes"
        except Exception:
            return "sem detalhes"

    # ------------------------------------------------------------ chamadas
    def _request(self, path: str, body: dict | None = None, timeout: float = 600) -> dict[str, Any]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _get(self, path: str, timeout: float = 5) -> dict[str, Any]:
        return self._request(path, None, timeout)

    def complete(self, prompt: str, n_predict: int, stop: list[str], temperature: float = 0.4) -> str:
        out = self._request("/completion", {
            "prompt": prompt, "n_predict": n_predict, "temperature": temperature, "top_p": 0.9,
            "repeat_penalty": 1.08, "stop": stop, "cache_prompt": True,
        })
        return out.get("content", "")

    def complete_stream(self, prompt: str, n_predict: int, stop: list[str], on_text, temperature: float = 0.4) -> str:
        """Igual a complete(), mas entrega o texto em pedaços conforme é gerado (Server-Sent Events)."""
        url = f"http://127.0.0.1:{self.port}/completion"
        body = json.dumps({
            "prompt": prompt, "n_predict": n_predict, "temperature": temperature, "top_p": 0.9,
            "repeat_penalty": 1.08, "stop": stop, "cache_prompt": True, "stream": True,
        }).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        parts: list[str] = []
        with urllib.request.urlopen(req, timeout=600) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "ignore").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    obj = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                piece = obj.get("content", "")
                if piece:
                    parts.append(piece)
                    on_text(piece)
                if obj.get("stop"):
                    break
        return "".join(parts)

    def tokenize(self, text: str) -> int:
        out = self._request("/tokenize", {"content": text, "add_special": False}, timeout=60)
        return len(out.get("tokens", []))
