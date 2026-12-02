"""Servidor local que derruba a conexão no meio do envio, como acontece com antivírus/rede instável."""
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.core.downloader import download

DATA = os.urandom(3_000_000)


def make_server(drop_after: int | None, support_range: bool = True, fail_status: int | None = None):
    hits = {"n": 0, "ranges": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            hits["n"] += 1
            if fail_status:
                self.send_response(fail_status)
                self.end_headers()
                return
            start = 0
            rng = self.headers.get("Range")
            hits["ranges"].append(rng)
            if rng and support_range:
                start = int(re.match(r"bytes=(\d+)-", rng).group(1))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(DATA) - 1}/{len(DATA)}")
            else:
                self.send_response(200)
            body = DATA[start:]
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            # Derruba a conexão após `drop_after` bytes nas duas primeiras requisições.
            if drop_after and hits["n"] <= 2:
                self.wfile.write(body[:drop_after])
                self.wfile.flush()
                self.connection.shutdown(2)
                return
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, hits


def test_resumes_after_connection_drops():
    srv, hits = make_server(drop_after=700_000)
    dest = Path(tempfile.mkdtemp()) / "modelo.gguf"
    state = {}
    try:
        download(f"http://127.0.0.1:{srv.server_port}/m", dest, state, min_size=1000, backoff=0.01, timeout=5)
    finally:
        srv.shutdown()
    assert dest.read_bytes() == DATA                  # arquivo íntegro
    assert hits["n"] == 3                              # 2 quedas + 1 conclusão
    assert hits["ranges"][1] == "bytes=700000-"        # retomou de onde parou
    assert state["progress"] == 1.0
    assert not dest.with_name("modelo.gguf.part").exists()


def test_server_without_range_restarts_cleanly():
    srv, hits = make_server(drop_after=500_000, support_range=False)
    dest = Path(tempfile.mkdtemp()) / "x.bin"
    try:
        download(f"http://127.0.0.1:{srv.server_port}/m", dest, min_size=1000, backoff=0.01, timeout=5)
    finally:
        srv.shutdown()
    assert dest.read_bytes() == DATA


def test_gives_clear_error_and_keeps_no_broken_file():
    srv, _ = make_server(drop_after=None, fail_status=403)
    dest = Path(tempfile.mkdtemp()) / "x.bin"
    try:
        with pytest.raises(ConnectionError, match="navegador"):
            download(f"http://127.0.0.1:{srv.server_port}/m", dest, backoff=0.01, timeout=5)
    finally:
        srv.shutdown()
    assert not dest.exists()


def test_incomplete_download_is_never_accepted():
    srv, hits = make_server(drop_after=100_000)
    dest = Path(tempfile.mkdtemp()) / "x.bin"
    try:
        with pytest.raises(ConnectionError):
            download(f"http://127.0.0.1:{srv.server_port}/m", dest, retries=2, backoff=0.01, timeout=5)
    finally:
        srv.shutdown()
    assert not dest.exists()                          # parcial fica só como .part para retomar depois
    assert dest.with_name("x.bin.part").exists()
