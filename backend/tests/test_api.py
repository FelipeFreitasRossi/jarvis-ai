from fastapi.testclient import TestClient

from app.main import app


def test_health_status_and_system_endpoints():
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok" and health["version"]

        status = client.get("/api/status").json()
        assert status["ai"]["available"] is False
        assert status["modules"]["monitoring"]["available"] is True
        assert status["modules"]["voice"]["available"] is False

        snap = client.get("/api/system").json()
        assert 0 <= snap["cpu"]["percent"] <= 100
        assert snap["memory"]["total_gb"] > 0

        procs = client.get("/api/system/processes?limit=5").json()
        assert len(procs) <= 5

        names = {t["name"] for t in client.get("/api/tools").json()}
        assert {"get_system_status", "list_top_processes"} <= names


def test_chat_without_key_and_conversation_listing():
    with TestClient(app) as client:
        r = client.post("/api/chat", json={"text": "Bom dia, Jarvis."})
        assert r.status_code == 200
        conv_id = r.json()["conversation_id"]
        msgs = client.get(f"/api/conversations/{conv_id}/messages").json()
        assert msgs[0]["content"] == "Bom dia, Jarvis."
        assert any(c["id"] == conv_id for c in client.get("/api/conversations").json())


def test_websocket_hello_and_chat_roundtrip():
    with TestClient(app) as client:
        with client.websocket_connect("/ws", headers={"origin": "http://localhost:5173"}) as ws:
            hello = ws.receive_json()
            assert hello["type"] == "hello"
            ws.send_json({"type": "chat", "text": "teste via websocket"})
            seen_roles = set()
            for _ in range(30):
                evt = ws.receive_json()
                if evt["type"] == "message":
                    seen_roles.add(evt["payload"]["role"])
                if {"user", "assistant"} <= seen_roles:
                    break
            assert {"user", "assistant"} <= seen_roles


def test_websocket_rejects_foreign_origin():
    import pytest
    from starlette.websockets import WebSocketDisconnect

    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws", headers={"origin": "http://evil.example"}) as ws:
                ws.receive_json()


def test_confirmation_unknown_returns_404():
    with TestClient(app) as client:
        assert client.post("/api/confirmations/abc", json={"approved": True}).status_code == 404


def test_voice_and_apps_endpoints():
    with TestClient(app) as client:
        voices = client.get("/api/tts/voices").json()
        assert any(v["id"] == "pt-BR-AntonioNeural" for v in voices["voices"])
        apps = client.get("/api/apps?query=calc").json()
        assert apps and apps[0]["name"] == "Calculadora"
        names = {t["name"] for t in client.get("/api/tools").json()}
        assert {"open_app", "close_app", "force_close_app", "window_action", "open_website"} <= names
        levels = {t["name"]: t["level"] for t in client.get("/api/tools").json()}
        assert levels["force_close_app"] == "sensitive" and levels["open_app"] == "controlled"


def test_diagnostics_endpoint():
    with TestClient(app) as client:
        report = client.get("/api/diagnostics").json()
        ids = {c["id"] for c in report["checks"]}
        assert {"backend", "ai", "voice_online", "voice_local", "windows", "dirs"} <= ids
        voices = client.get("/api/tts/voices").json()
        assert len(voices["voices"]) >= 3 and len(voices["local_voices"]) == 3
