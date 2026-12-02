"""IA embutida: roda um modelo de linguagem dentro do próprio backend.

Usa a biblioteca llama.cpp (llama-cpp-python), gratuita e de código aberto,
com modelos Qwen2.5 Instruct em formato GGUF. Não depende de nenhum programa
externo, conta, chave ou internet (depois que o modelo é baixado uma vez).

O modelo recebe as ferramentas do JARVIS no formato de tool calling do Qwen
(<tool_call>{...}</tool_call>), e este módulo converte a resposta no mesmo
formato usado pelo restante do sistema.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

MODELS: list[dict[str, Any]] = [
    {
        "id": "qwen2.5-3b",
        "name": "Qwen2.5 3B",
        "file": "qwen2.5-3b-instruct-q4_k_m.gguf",
        "url": "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf",
        "size_gb": 2.1,
        "ram_gb": 8,
        "note": "Recomendado: conversa melhor e usa ferramentas com mais precisão.",
    },
    {
        "id": "qwen2.5-1.5b",
        "name": "Qwen2.5 1.5B",
        "file": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "url": "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "size_gb": 1.12,
        "ram_gb": 4,
        "note": "Mais leve e rápido, para PCs com pouca memória.",
    },
]
MODEL_IDS = {m["id"] for m in MODELS}

_TOOL_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
_TIME_LINE = re.compile(r"\n*Data e hora atuais:[^\n]*", re.S)


def _physical_cores() -> int:
    """Núcleos físicos: usar todos os lógicos (hyper-threading) costuma deixar o modelo mais lento."""
    try:
        import psutil

        n = psutil.cpu_count(logical=False)
        if n:
            return max(2, n)
    except Exception:
        pass
    return max(2, (os.cpu_count() or 4) // 2)


def has_package() -> bool:
    try:
        import llama_cpp  # noqa: F401
        return True
    except ImportError:
        return False


# --------------------------------------------------------------- prompt
def _compact_tool(t: dict[str, Any]) -> dict[str, Any]:
    """Esquema enxuto (menos tokens = respostas mais rápidas no processador)."""
    fn = t["function"]
    params = fn.get("parameters", {})
    props = {}
    for name, p in params.get("properties", {}).items():
        q = {k: v for k, v in p.items() if k in ("type", "description", "enum", "default")}
        if "anyOf" in p and "type" not in q:
            q["type"] = next((x.get("type") for x in p["anyOf"] if x.get("type") != "null"), "string")
        props[name] = q
    out = {"name": fn["name"], "description": fn.get("description", "")}
    if props:
        out["parameters"] = {"type": "object", "properties": props, "required": params.get("required", [])}
    return {"type": "function", "function": out}


def build_prompt(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> str:
    """Monta o prompt no formato ChatML do Qwen2.5, com ferramentas no estilo Hermes.

    A linha de data/hora sai do início do prompt e vai para o fim, para que o
    começo (persona + ferramentas) seja sempre idêntico e o llama.cpp
    reaproveite o processamento entre uma pergunta e outra.
    """
    system = ""
    rest = messages
    if messages and messages[0]["role"] == "system":
        system = messages[0]["content"] or ""
        rest = messages[1:]
    time_note = ""
    m = _TIME_LINE.search(system)
    if m:
        time_note = m.group(0).strip()
        system = _TIME_LINE.sub("", system).rstrip()

    if tools:
        lines = "\n".join(json.dumps(_compact_tool(t), ensure_ascii=False) for t in tools)
        system += (
            "\n\n# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
            "You are provided with function signatures within <tools></tools> XML tags:\n<tools>\n"
            f"{lines}\n</tools>\n\n"
            "For each function call, return a json object with function name and arguments within "
            "<tool_call></tool_call> XML tags:\n<tool_call>\n{\"name\": <function-name>, \"arguments\": <args-json-object>}\n</tool_call>"
        )

    parts = [f"<|im_start|>system\n{system}<|im_end|>"]
    last_user = max((i for i, msg in enumerate(rest) if msg["role"] == "user"), default=-1)
    i = 0
    while i < len(rest):
        msg = rest[i]
        role = msg["role"]
        if role == "user":
            content = msg.get("content") or ""
            if i == last_user and time_note:
                content = f"{content}\n\n({time_note})"
            parts.append(f"<|im_start|>user\n{content}<|im_end|>")
        elif role == "assistant":
            body = (msg.get("content") or "").strip()
            for call in msg.get("tool_calls") or []:
                fn = call.get("function", call)
                args = fn.get("arguments") or "{}"
                try:
                    args_obj = json.loads(args) if isinstance(args, str) else args
                except json.JSONDecodeError:
                    args_obj = {}
                body += ("\n" if body else "") + "<tool_call>\n" + json.dumps({"name": fn["name"], "arguments": args_obj}, ensure_ascii=False) + "\n</tool_call>"
            parts.append(f"<|im_start|>assistant\n{body}<|im_end|>")
        elif role == "tool":
            # Respostas de ferramentas consecutivas vão juntas numa mensagem "user".
            chunk = []
            while i < len(rest) and rest[i]["role"] == "tool":
                chunk.append(f"<tool_response>\n{rest[i].get('content', '')}\n</tool_response>")
                i += 1
            parts.append("<|im_start|>user\n" + "\n".join(chunk) + "<|im_end|>")
            continue
        i += 1
    parts.append("<|im_start|>assistant\n")
    return "\n".join(parts)


def parse_output(text: str, known_tools: set[str] | None = None) -> dict[str, Any]:
    """Separa texto e chamadas de ferramenta da saída do modelo."""
    calls = []
    for raw in _TOOL_CALL.findall(text):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        name = obj.get("name")
        if not name or (known_tools is not None and name not in known_tools):
            continue
        args = obj.get("arguments", {})
        calls.append({
            "id": f"call_{uuid.uuid4().hex[:8]}",
            "name": name,
            "arguments": json.dumps(args if isinstance(args, dict) else {}, ensure_ascii=False),
        })
    content = _TOOL_CALL.sub("", text)
    content = re.sub(r"</?tool_call>", "", content).strip()
    return {"content": content or None, "tool_calls": calls}


# --------------------------------------------------------------- motor
class LocalLLM:
    """Carrega o modelo uma vez e atende uma requisição por vez."""

    def __init__(self, models_dir: Path, model_id: str = "qwen2.5-3b", n_ctx: int = 8192,
                 n_threads: int | None = None, max_tokens: int = 512):
        self.models_dir = models_dir
        self.model_id = model_id if model_id in MODEL_IDS else MODELS[0]["id"]
        self.n_ctx = n_ctx
        self.n_threads = n_threads or _physical_cores()
        self.max_tokens = max_tokens
        self._llm = None
        self._loaded_id: str | None = None
        self._lock = threading.Lock()
        self.error: str | None = None
        self.downloads: dict[str, dict] = {}
        self.loading = False
        # No Windows o motor é o servidor oficial do llama.cpp (compatível com qualquer processador).
        from app.ai.llama_server import LlamaServer

        self.server = LlamaServer(models_dir.parent / "llama", ctx=n_ctx, threads=self.n_threads)
        self.use_server = sys.platform == "win32" or self.server.installed()

    def runtime_ready(self) -> bool:
        return self.server.installed() if self.use_server else has_package()

    # ---------------------------------------------------------- arquivos
    def info(self, model_id: str) -> dict[str, Any]:
        return next(m for m in MODELS if m["id"] == model_id)

    def path_for(self, model_id: str) -> Path:
        return self.models_dir / self.info(model_id)["file"]

    def is_installed(self, model_id: str) -> bool:
        p = self.path_for(model_id)
        return p.is_file() and p.stat().st_size > 100_000_000

    def installed(self) -> list[str]:
        return [m["id"] for m in MODELS if self.is_installed(m["id"])]

    def active_model(self) -> str | None:
        """Modelo escolhido; se não estiver baixado, usa qualquer outro já baixado."""
        if self.is_installed(self.model_id):
            return self.model_id
        inst = self.installed()
        return inst[0] if inst else None

    def catalog(self) -> list[dict[str, Any]]:
        return [
            {**m, "installed": self.is_installed(m["id"]),
             "active": m["id"] == self.active_model(), "download": self.downloads.get(m["id"])}
            for m in MODELS
        ]

    def status(self) -> dict[str, Any]:
        pkg = self.runtime_ready()
        active = self.active_model()
        if not pkg:
            reason = ("O motor de IA ainda não foi instalado. Clique em Instalar motor em Configurações → Inteligência artificial, "
                      "ou rode install.bat.")
        elif active is None:
            reason = "O modelo de IA ainda não foi baixado. Baixe em Configurações → Inteligência artificial."
        else:
            reason = self.error
        return {
            "available": pkg and active is not None and self.error is None,
            "package": pkg,
            "model": self.info(active)["name"] if active else None,
            "loaded": self._loaded_id is not None,
            "loading": self.loading,
            "reason": reason,
            "runtime": "llama-server" if self.use_server else "llama-cpp-python",
            "runtime_install": self.server.install_state or None,
        }

    def install_runtime(self) -> None:
        self.server.install()
        self.error = None

    def shutdown(self) -> None:
        self.server.stop()

    def select(self, model_id: str) -> None:
        if model_id not in MODEL_IDS:
            raise ValueError("Modelo desconhecido.")
        self.model_id = model_id
        self.error = None

    # ---------------------------------------------------------- execução
    def _ensure_loaded(self):
        active = self.active_model()
        if active is None:
            raise RuntimeError(self.status()["reason"])
        if self.use_server:
            if self.server.running() and self._loaded_id == active:
                return self.server
            self.loading = True
            try:
                started = time.time()
                self.server.start(self.path_for(active))
                self._loaded_id = active
                self.error = None
                log.info("Modelo %s carregado no motor em %.1fs.", active, time.time() - started)
            except Exception as exc:
                self._loaded_id = None
                self.error = f"{exc} Se o problema continuar, apague data\\models\\{self.path_for(active).name} e baixe de novo."
                raise RuntimeError(self.error) from exc
            finally:
                self.loading = False
            return self.server
        if self._llm is not None and self._loaded_id == active:
            return self._llm
        from llama_cpp import Llama

        self.loading = True
        try:
            started = time.time()
            self._llm = None
            self._llm = Llama(
                model_path=str(self.path_for(active)),
                n_ctx=self.n_ctx,
                n_threads=self.n_threads,
                n_batch=512,
                verbose=False,
            )
            self._loaded_id = active
            self.error = None
            log.info("Modelo %s carregado em %.1fs (%d threads).", active, time.time() - started, self.n_threads)
        except Exception as exc:
            self.error = (f"Falha ao carregar o modelo de IA ({exc}). O arquivo pode estar incompleto ou corrompido: "
                          f"apague data\\models\\{self.path_for(active).name} e baixe de novo.")
            raise
        finally:
            self.loading = False
        return self._llm

    def generate(self, prompt: str, on_text=None) -> str:
        stop = ["<|im_end|>", "<|endoftext|>", "<|im_start|>"]
        with self._lock:
            llm = self._ensure_loaded()
            if self.use_server:
                if on_text is not None:
                    return llm.complete_stream(prompt, self.max_tokens, stop, on_text)
                return llm.complete(prompt, self.max_tokens, stop)
            if on_text is not None:
                parts = []
                for chunk in llm.create_completion(prompt, max_tokens=self.max_tokens, temperature=0.4, top_p=0.9,
                                                   repeat_penalty=1.08, stop=stop, stream=True):
                    piece = chunk["choices"][0]["text"]
                    if piece:
                        parts.append(piece)
                        on_text(piece)
                return "".join(parts)
            # Mantém espaço para a resposta: corta o histórico se o prompt ficar grande demais.
            out = llm.create_completion(
                prompt,
                max_tokens=self.max_tokens,
                temperature=0.4,
                top_p=0.9,
                repeat_penalty=1.08,
                stop=["<|im_end|>", "<|endoftext|>", "<|im_start|>"],
            )
            return out["choices"][0]["text"]

    def count_tokens(self, text: str) -> int:
        with self._lock:
            llm = self._ensure_loaded()
            if self.use_server:
                return llm.tokenize(text)
            return len(llm.tokenize(text.encode("utf-8"), add_bos=False, special=True))

    def warmup(self, prefix: str) -> None:
        """Processa a parte fixa do prompt (persona + ferramentas) antes da primeira pergunta."""
        try:
            with self._lock:
                llm = self._ensure_loaded()
                if self.use_server:
                    llm.complete(prefix, 1, [], temperature=0)
                else:
                    llm.create_completion(prefix, max_tokens=1, temperature=0)
        except Exception as exc:
            log.warning("Aquecimento do modelo falhou: %s", exc)

    async def download(self, model_id: str) -> None:
        """Baixa o modelo com retomada automática (ver app.core.downloader)."""
        from app.core.downloader import download

        info = self.info(model_id)
        state = {"state": "downloading", "progress": 0.0, "error": None}
        self.downloads[model_id] = state
        try:
            await asyncio.to_thread(download, info["url"], self.path_for(model_id), state, 100_000_000)
            state.update(state="done", progress=1.0, error=None)
            self.error = None
        except Exception as exc:
            state.update(state="error", error=str(exc))
            raise

    def import_from(self, folders: list[Path]) -> str | None:
        """Procura um modelo baixado pelo navegador (ex.: pasta Downloads) e move para data/models."""
        self.models_dir.mkdir(parents=True, exist_ok=True)
        for folder in folders:
            if not folder.is_dir():
                continue
            for m in MODELS:
                src = folder / m["file"]
                if src.is_file() and src.stat().st_size > 100_000_000:
                    dest = self.path_for(m["id"])
                    import shutil

                    shutil.move(str(src), str(dest))
                    self.error = None
                    return m["id"]
        return None


class _ToolCallFilter:
    """Repassa o texto gerado, mas esconde qualquer <tool_call>...</tool_call> (não deve ser falado)."""

    TAG = "<tool_call>"

    def __init__(self, emit):
        self.emit = emit
        self.buf = ""
        self.blocked = False

    def feed(self, piece: str) -> None:
        if self.blocked:
            return
        self.buf += piece
        idx = self.buf.find(self.TAG)
        if idx >= 0:
            if idx:
                self.emit(self.buf[:idx])
            self.blocked = True
            self.buf = ""
            return
        safe = len(self.buf) - (len(self.TAG) - 1)   # segura um possível começo de "<tool_call>"
        if safe > 0:
            self.emit(self.buf[:safe])
            self.buf = self.buf[safe:]

    def close(self) -> None:
        if not self.blocked and self.buf:
            self.emit(self.buf)
        self.buf = ""


class EmbeddedChatClient:
    """Implementa a interface ChatClient do motor usando a IA embutida."""

    supports_streaming = True

    def __init__(self, llm: LocalLLM, ctx_margin: int = 700):
        self.llm = llm
        self.ctx_margin = ctx_margin

    async def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], on_delta=None) -> dict[str, Any]:
        msgs = list(messages)
        prompt = build_prompt(msgs, tools)
        # Se passar do contexto, descarta as mensagens mais antigas (mantém sistema e a última).
        limit = self.llm.n_ctx - self.llm.max_tokens - self.ctx_margin
        while len(msgs) > 2 and await asyncio.to_thread(self.llm.count_tokens, prompt) > limit:
            del msgs[1]
            prompt = build_prompt(msgs, tools)
        if on_delta is None:
            text = await asyncio.to_thread(self.llm.generate, prompt)
            return parse_output(text, {t["function"]["name"] for t in tools})

        # Streaming: o texto chega pedaço a pedaço numa thread; uma fila leva ao loop assíncrono em ordem.
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        filt = _ToolCallFilter(lambda s: loop.call_soon_threadsafe(queue.put_nowait, s))

        async def pump():
            while True:
                item = await queue.get()
                if item is None:
                    return
                await on_delta(item)

        pumper = asyncio.create_task(pump())

        def run():
            try:
                return self.llm.generate(prompt, filt.feed)
            finally:
                filt.close()
                loop.call_soon_threadsafe(queue.put_nowait, None)

        try:
            text = await asyncio.to_thread(run)
        finally:
            await pumper
        return parse_output(text, {t["function"]["name"] for t in tools})
