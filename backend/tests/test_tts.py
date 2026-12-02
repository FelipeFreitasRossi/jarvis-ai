from app.voice.tts import DEFAULT_VOICE, clean_for_speech, format_rate, validate_voice


def test_clean_for_speech_strips_markdown_links_and_thinking():
    out = clean_for_speech("<think>plano</think>**Pronto!** Veja [aqui](https://x.com) e `npm run dev` 🚀\n- item")
    assert "plano" not in out and "**" not in out and "https" not in out and "🚀" not in out
    assert "Pronto!" in out and "aqui" in out and "npm run dev" in out


def test_voice_validation_uses_allowlist():
    assert validate_voice("pt-BR-FranciscaNeural") == "pt-BR-FranciscaNeural"
    assert validate_voice("<script>") == DEFAULT_VOICE
    assert validate_voice(None, "pt-BR-ThalitaMultilingualNeural") == "pt-BR-ThalitaMultilingualNeural"
    assert validate_voice(None, "en-US-AndrewNeural") == "en-US-AndrewNeural"  # configurada no .env


def test_rate_is_clamped():
    assert format_rate(10) == "+10%" and format_rate(-80) == "-50%" and format_rate(0) == "+0%"


def test_long_text_is_truncated_on_sentence():
    out = clean_for_speech("Frase curta. " * 300)
    assert len(out) <= 1500 and out.endswith(".")


# ------------------------------------------------------------ serviço de voz
import asyncio  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from app.voice import tts as tts_mod  # noqa: E402
from app.voice.tts import PiperEngine, TTSService, TTSUnavailable  # noqa: E402


class FakePiper(PiperEngine):
    def __init__(self, ok=True):
        super().__init__(Path("nao-existe.onnx"))
        self.ok = ok
        self.calls = 0

    @property
    def installed(self):
        return self.ok

    def synthesize(self, text, rate_percent, voice_id=None):
        self.calls += 1
        if not self.ok:
            raise TTSUnavailable("sem modelo")
        return b"RIFF-local"


def _edge_ok(calls):
    async def fake(text, voice, rate, pitch):
        calls.append((text, voice, rate, pitch))
        return b"ID3-online"
    return fake


async def _edge_403(text, voice, rate, pitch):
    raise RuntimeError("403, message='Invalid response status'")


def test_edge_is_used_first_with_pitch_and_rate(monkeypatch):
    calls = []
    monkeypatch.setattr(tts_mod, "_edge", _edge_ok(calls))
    svc = TTSService(piper=FakePiper())
    r = asyncio.run(svc.synthesize("Olá.", "pt-BR-AntonioNeural", rate=-5, pitch=-3))
    assert r.engine == "edge" and r.mime == "audio/mpeg"
    assert calls[0][2:] == ("-5%", "-3Hz")


def test_falls_back_to_local_neural_voice_when_edge_blocked(monkeypatch):
    monkeypatch.setattr(tts_mod, "_edge", _edge_403)
    piper = FakePiper()
    svc = TTSService(piper=piper)
    r = asyncio.run(svc.synthesize("Bom dia.", "pt-BR-AntonioNeural"))
    assert r.engine == "piper" and r.mime == "audio/wav"
    assert "403" in svc.last_error


def test_edge_cooldown_after_repeated_failures(monkeypatch):
    monkeypatch.setattr(tts_mod, "_edge", _edge_403)
    svc = TTSService(piper=FakePiper())
    asyncio.run(svc.synthesize("Um.", "pt-BR-AntonioNeural"))
    asyncio.run(svc.synthesize("Dois.", "pt-BR-AntonioNeural"))
    assert svc.status()["edge"]["cooling_down"] is True
    calls = []
    monkeypatch.setattr(tts_mod, "_edge", _edge_ok(calls))
    r = asyncio.run(svc.synthesize("Três.", "pt-BR-AntonioNeural"))
    assert r.engine == "piper" and calls == []          # não insiste no serviço bloqueado


def test_error_when_no_engine_available(monkeypatch):
    monkeypatch.setattr(tts_mod, "_edge", _edge_403)
    svc = TTSService(piper=FakePiper(ok=False))
    with pytest.raises(TTSUnavailable):
        asyncio.run(svc.synthesize("Oi.", "pt-BR-AntonioNeural"))


def test_short_phrases_are_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(tts_mod, "_edge", _edge_ok(calls))
    svc = TTSService(piper=FakePiper())
    for _ in range(3):
        asyncio.run(svc.synthesize("À sua disposição.", "pt-BR-AntonioNeural"))
    assert len(calls) == 1


def test_forced_local_engine(monkeypatch):
    calls = []
    monkeypatch.setattr(tts_mod, "_edge", _edge_ok(calls))
    svc = TTSService(piper=FakePiper())
    r = asyncio.run(svc.synthesize("Teste.", "pt-BR-AntonioNeural", engine="piper"))
    assert r.engine == "piper" and calls == []


def test_speech_cleanup_reads_units_and_paths_naturally():
    out = clean_for_speech(r"Baixando a 120 MB/s em C:\Users\User\Desktop\UrbanShop, latência 35 ms.")
    assert "megabytes por segundo" in out and "UrbanShop" in out and "C:" not in out and "milissegundos" in out
