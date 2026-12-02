import asyncio
import sys
import tempfile
import types
from pathlib import Path

from app.voice import tts as tts_mod
from app.voice.tts import LOCAL_VOICES, PiperEngine, TTSService, validate_voice


def _models_dir(*voices):
    d = Path(tempfile.mkdtemp(prefix="voices-"))
    for v in voices:
        (d / f"pt_BR-{v}-medium.onnx").write_bytes(b"x")
        (d / f"pt_BR-{v}-medium.onnx.json").write_text("{}")
    return d


def test_catalog_lists_all_local_voices_and_marks_installed():
    eng = PiperEngine(_models_dir("cadu"))
    cat = {c["id"]: c["installed"] for c in eng.catalog()}
    assert set(cat) == {v["id"] for v in LOCAL_VOICES}
    assert cat["cadu"] is True and cat["faber"] is False


def test_resolve_prefers_requested_then_default_then_any():
    eng = PiperEngine(_models_dir("cadu", "jeff"), default_voice="faber")
    assert eng.resolve("jeff") == "jeff"
    assert eng.resolve("faber") == "cadu"   # padrão não baixado → primeira instalada
    assert PiperEngine(_models_dir()).resolve(None) is None


def test_static_list_has_multiple_voices_and_multilingual_is_valid():
    assert len(tts_mod.VOICES) >= 5
    assert validate_voice("en-US-AndrewMultilingualNeural") == "en-US-AndrewMultilingualNeural"


def test_online_voice_list_filters_portuguese_and_multilingual(monkeypatch):
    fake = types.ModuleType("edge_tts")

    async def list_voices():
        return [
            {"ShortName": "pt-BR-AntonioNeural", "Locale": "pt-BR", "Gender": "Male"},
            {"ShortName": "pt-BR-FranciscaNeural", "Locale": "pt-BR", "Gender": "Female"},
            {"ShortName": "en-US-AndrewMultilingualNeural", "Locale": "en-US", "Gender": "Male"},
            {"ShortName": "en-US-GuyNeural", "Locale": "en-US", "Gender": "Male"},
            {"ShortName": "ja-JP-NanamiNeural", "Locale": "ja-JP", "Gender": "Female"},
        ]

    fake.list_voices = list_voices
    monkeypatch.setitem(sys.modules, "edge_tts", fake)
    monkeypatch.setitem(tts_mod._online_cache, "voices", None)
    ids = [v["id"] for v in asyncio.run(tts_mod.list_online_voices())]
    assert ids[0] == "pt-BR-AntonioNeural"
    assert "en-US-AndrewMultilingualNeural" in ids
    assert "en-US-GuyNeural" not in ids and "ja-JP-NanamiNeural" not in ids
    monkeypatch.setitem(tts_mod._online_cache, "voices", None)


def test_online_list_falls_back_when_offline(monkeypatch):
    fake = types.ModuleType("edge_tts")

    async def list_voices():
        raise OSError("sem internet")

    fake.list_voices = list_voices
    monkeypatch.setitem(sys.modules, "edge_tts", fake)
    monkeypatch.setitem(tts_mod._online_cache, "voices", None)
    assert asyncio.run(tts_mod.list_online_voices()) == tts_mod.VOICES


def test_diagnostics_flags_missing_ai_and_voice(monkeypatch):
    from app.core import diagnostics
    from app.core.config import Settings
    from app.security.paths import PathGuard

    base = Path(tempfile.mkdtemp())
    container = types.SimpleNamespace(
        settings=Settings(ai_provider="openai", openai_api_key="", openai_base_url=""),
        tts=TTSService(piper=PiperEngine(_models_dir())),
        paths=PathGuard([str(base)]),
    )
    monkeypatch.setitem(sys.modules, "edge_tts", None)  # simula pacote ausente
    report = asyncio.run(diagnostics.run(container))
    by_id = {c["id"]: c for c in report["checks"]}
    assert by_id["backend"]["status"] == "ok"
    assert by_id["ai"]["status"] == "error" and "setup_env" in by_id["ai"]["fix"]
    assert by_id["voice_online"]["status"] == "error"
    assert by_id["voice_local"]["status"] == "error"       # sem nenhuma voz neural → erro
    assert by_id["dirs"]["status"] == "ok"
    assert all(c["fix"] for c in report["checks"] if c["status"] != "ok" and c["id"] != "windows")
