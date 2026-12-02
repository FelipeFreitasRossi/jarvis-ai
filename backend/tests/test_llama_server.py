import sys
import tempfile
from pathlib import Path

import pytest

from app.ai.llama_server import LlamaServer, pick_asset
from app.ai.local_llm import MODELS, LocalLLM

FAKE = [sys.executable, str(Path(__file__).parent / "fakes" / "fake_llama_server.py")]


def test_pick_asset_chooses_windows_cpu_zip():
    release = {"assets": [
        {"name": "cudart-llama-bin-win-cuda-12.4-x64.zip", "browser_download_url": "u1"},
        {"name": "llama-b9999-bin-win-cuda-12.4-x64.zip", "browser_download_url": "u2"},
        {"name": "llama-b9999-bin-win-cpu-arm64.zip", "browser_download_url": "u3"},
        {"name": "llama-b9999-bin-win-cpu-x64.zip", "browser_download_url": "u4"},
    ]}
    assert pick_asset(release) == ("llama-b9999-bin-win-cpu-x64.zip", "u4")
    with pytest.raises(RuntimeError):
        pick_asset({"assets": []})


def test_server_lifecycle_complete_tokenize_and_stop():
    srv = LlamaServer(Path(tempfile.mkdtemp()), command_prefix=FAKE)
    try:
        srv.start(Path("modelo.gguf"), timeout=20)
        assert srv.running()
        out = srv.complete("<|im_start|>user\nabre o spotify<|im_end|>\n<|im_start|>assistant\n", 50, ["<|im_end|>"])
        assert out == "eco: abre o spotify. Segunda frase aqui."
        assert srv.tokenize("um dois tres") == 3
        srv.start(Path("modelo.gguf"))           # mesmo modelo: não reinicia
        pid = srv.proc.pid
        srv.start(Path("outro.gguf"), timeout=20)  # outro modelo: reinicia
        assert srv.proc.pid != pid
    finally:
        srv.stop()
    assert not srv.running()


def test_server_crash_reports_log_tail():
    srv = LlamaServer(Path(tempfile.mkdtemp()), command_prefix=FAKE)
    with pytest.raises(RuntimeError, match="illegal model file"):
        srv.start(Path("crash.gguf"), timeout=20)
    assert not srv.running()


def test_local_llm_uses_server_runtime():
    d = Path(tempfile.mkdtemp()) / "models"
    d.mkdir()
    with (d / MODELS[1]["file"]).open("wb") as fh:
        fh.truncate(150_000_000)
    llm = LocalLLM(d)
    llm.server.command_prefix = FAKE
    llm.use_server = True
    try:
        assert llm.status()["available"] is True and llm.status()["runtime"] == "llama-server"
        assert llm.generate("<|im_start|>user\noi<|im_end|>\n<|im_start|>assistant\n") == "eco: oi. Segunda frase aqui."
        assert llm.count_tokens("a b c d") == 4
        assert llm.status()["loaded"] is True
    finally:
        llm.shutdown()


def test_runtime_missing_is_explained():
    llm = LocalLLM(Path(tempfile.mkdtemp()) / "models")
    llm.use_server = True
    st = llm.status()
    assert st["available"] is False and "motor de IA" in st["reason"]


def test_install_downloads_release_and_extracts(monkeypatch):
    import io
    import json
    import threading
    import zipfile
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    import app.ai.llama_server as ls

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(ls.EXE_NAME, b"binario" * 200_000)
        z.writestr("ggml-cpu-haswell.dll", b"x")
    payload = buf.getvalue()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/latest":
                body = json.dumps({"tag_name": "b9999", "assets": [
                    {"name": "llama-b9999-bin-win-cpu-x64.zip", "browser_download_url": f"http://127.0.0.1:{srv.server_port}/zip"}]}).encode()
            else:
                body = payload
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(ls, "RELEASES_API", f"http://127.0.0.1:{srv.server_port}/latest")
    root = Path(tempfile.mkdtemp())
    s = LlamaServer(root)
    try:
        exe = s.install()
    finally:
        srv.shutdown()
    assert exe.name == ls.EXE_NAME and exe.is_file()
    assert s.install_state["state"] == "done" and s.install_state["version"] == "b9999"
    assert not list(root.glob("*.zip"))


def test_streaming_delivers_pieces_in_order():
    srv = LlamaServer(Path(tempfile.mkdtemp()), command_prefix=FAKE)
    pieces = []
    try:
        srv.start(Path("m.gguf"), timeout=20)
        full = srv.complete_stream("<|im_start|>user\nola<|im_end|>\n", 50, [], pieces.append)
    finally:
        srv.stop()
    assert full == "eco: ola. Segunda frase aqui." and "".join(pieces) == full and len(pieces) > 3


def test_embedded_client_streams_text_but_hides_tool_calls():
    import asyncio

    from app.ai.local_llm import EmbeddedChatClient

    d = Path(tempfile.mkdtemp()) / "models"
    d.mkdir()
    with (d / MODELS[1]["file"]).open("wb") as fh:
        fh.truncate(150_000_000)
    llm = LocalLLM(d)
    llm.server.command_prefix = FAKE
    llm.use_server = True
    client = EmbeddedChatClient(llm)
    tools = [{"type": "function", "function": {"name": "get_system_status", "description": "x", "parameters": {"type": "object", "properties": {}}}}]

    async def run(text):
        got = []

        async def on_delta(t):
            got.append(t)
        out = await client.complete([{"role": "system", "content": "S"}, {"role": "user", "content": text}], tools, on_delta=on_delta)
        return out, "".join(got)

    try:
        out, spoken = asyncio.run(run("bom dia"))
        assert spoken == "eco: bom dia. Segunda frase aqui." and out["tool_calls"] == []
        out, spoken = asyncio.run(run("ferramenta por favor"))
        assert out["tool_calls"][0]["name"] == "get_system_status"
        assert spoken.strip() == "Vou verificar." and "tool_call" not in spoken
    finally:
        llm.shutdown()
