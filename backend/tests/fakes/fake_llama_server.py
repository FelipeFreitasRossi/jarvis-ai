"""Imita o llama-server: /health (após 'carregar'), /completion (com e sem stream) e /tokenize."""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

args = sys.argv[1:]
port = int(args[args.index("--port") + 1])
model = args[args.index("-m") + 1]
if "crash" in model:
    print("error: illegal model file")
    sys.exit(1)
ready_at = time.time() + 0.6


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok"}) if time.time() > ready_at else self._send(503, {"status": "loading model"})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/tokenize":
            return self._send(200, {"tokens": list(range(len(data["content"].split())))})
        last_user = data["prompt"].split("<|im_start|>user\n")[-1].split("<|im_end|>")[0].strip()
        if last_user.startswith("ferramenta"):
            answer = 'Vou verificar.\n<tool_call>\n{"name": "get_system_status", "arguments": {}}\n</tool_call>'
        else:
            answer = f"eco: {last_user}. Segunda frase aqui."
        if not data.get("stream"):
            return self._send(200, {"content": answer})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        for i in range(0, len(answer), 4):
            self.wfile.write(f"data: {json.dumps({'content': answer[i:i + 4], 'stop': False})}\n\n".encode())
            self.wfile.flush()
            time.sleep(0.005)
        self.wfile.write(f"data: {json.dumps({'content': '', 'stop': True})}\n\n".encode())
        self.wfile.flush()
        self.close_connection = True


HTTPServer(("127.0.0.1", port), H).serve_forever()
