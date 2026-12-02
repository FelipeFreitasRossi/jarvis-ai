"""Síntese de voz neural gratuita, com dois motores e reserva automática.

1. Edge TTS (online): vozes neurais da Microsoft, as mais naturais. Gratuito
   e sem chave, mas o serviço às vezes limita o uso (erro 403).
2. Piper (local): voz neural que roda no próprio PC, sem internet e sem
   limites. Um pouco menos expressiva, mas nada robótica.

No modo "auto" o JARVIS tenta o Edge e, se falhar, usa o Piper. Só se os dois
falharem o frontend recorre à voz do navegador.
"""
from __future__ import annotations

import asyncio
import io
import logging
import re
import time
import wave
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Literal

log = logging.getLogger(__name__)

Engine = Literal["auto", "edge", "piper"]

# Vozes online gratuitas. As brasileiras são nativas; as multilíngues falam
# português muito bem, às vezes com um leve sotaque. A lista real é conferida
# no serviço quando há internet (list_online_voices).
VOICES: list[dict[str, str]] = [
    {"id": "pt-BR-AntonioNeural", "name": "Antonio", "gender": "masculina", "note": "Brasileira, grave e calma (padrão)"},
    {"id": "pt-BR-FranciscaNeural", "name": "Francisca", "gender": "feminina", "note": "Brasileira, natural e expressiva"},
    {"id": "pt-BR-ThalitaMultilingualNeural", "name": "Thalita", "gender": "feminina", "note": "Brasileira, multilíngue e muito fluida"},
    {"id": "en-US-AndrewMultilingualNeural", "name": "Andrew", "gender": "masculina", "note": "Multilíngue, calorosa; leve sotaque"},
    {"id": "en-US-BrianMultilingualNeural", "name": "Brian", "gender": "masculina", "note": "Multilíngue, descontraída; leve sotaque"},
    {"id": "en-US-AvaMultilingualNeural", "name": "Ava", "gender": "feminina", "note": "Multilíngue, expressiva; leve sotaque"},
    {"id": "en-US-EmmaMultilingualNeural", "name": "Emma", "gender": "feminina", "note": "Multilíngue, clara; leve sotaque"},
]

# Vozes locais (Piper), gratuitas e sem internet. Arquivos pt_BR-<id>-medium.onnx.
LOCAL_VOICES: list[dict[str, str]] = [
    {"id": "faber", "name": "Faber", "gender": "masculina", "note": "Clara e neutra (padrão)"},
    {"id": "cadu", "name": "Cadu", "gender": "masculina", "note": "Jovem e natural"},
    {"id": "jeff", "name": "Jeff", "gender": "masculina", "note": "Grave"},
]
PIPER_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR"

_online_cache: dict = {"at": 0.0, "voices": None}
DEFAULT_VOICE = "pt-BR-AntonioNeural"
MAX_CHARS = 1500

_VOICE_ID = re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")


class TTSUnavailable(RuntimeError):
    pass


# ----------------------------------------------------------------- validação
def _gender(g: str) -> str:
    return "feminina" if g.lower().startswith("f") else "masculina"


async def list_online_voices(max_age: float = 6 * 3600) -> list[dict[str, str]]:
    """Vozes disponíveis no serviço online: todas pt-BR + multilíngues. Usa a lista fixa se offline."""
    if _online_cache["voices"] is not None and time.time() - _online_cache["at"] < max_age:
        return _online_cache["voices"]
    try:
        import edge_tts

        raw = await asyncio.wait_for(edge_tts.list_voices(), timeout=8)
    except Exception as exc:
        log.info("Lista de vozes online indisponível (%s); usando a lista padrão.", exc)
        return VOICES
    known = {v["id"]: v for v in VOICES}
    result: dict[str, dict[str, str]] = {}
    for v in raw:
        short, locale = v.get("ShortName", ""), v.get("Locale", "")
        if locale == "pt-BR" or ("Multilingual" in short and locale.startswith(("en-", "pt-"))):
            name = short.split("-")[-1].replace("MultilingualNeural", "").replace("Neural", "")
            note = "Brasileira" if locale == "pt-BR" else "Multilíngue; leve sotaque"
            result[short] = known.get(short) or {"id": short, "name": name, "gender": _gender(v.get("Gender", "")), "note": note}
    if not result:
        return VOICES
    ordered = [result.pop(v["id"]) for v in VOICES if v["id"] in result] + sorted(result.values(), key=lambda x: (not x["id"].startswith("pt-BR"), x["name"]))
    _online_cache.update(at=time.time(), voices=ordered)
    return ordered


def validate_voice(voice: str | None, configured: str | None = None) -> str:
    allowed = {v["id"] for v in VOICES} | {v["id"] for v in (_online_cache["voices"] or [])}
    if configured and _VOICE_ID.match(configured):
        allowed.add(configured)
    if voice and voice in allowed:
        return voice
    if configured and configured in allowed:
        return configured
    return DEFAULT_VOICE


def format_rate(rate: int) -> str:
    rate = max(-50, min(50, int(rate)))
    return f"{rate:+d}%"


def format_pitch(pitch: int) -> str:
    pitch = max(-20, min(20, int(pitch)))
    return f"{pitch:+d}Hz"


# Siglas que soam melhor soletradas ou adaptadas ao português.
_SPOKEN = {
    r"\bKB/s\b": "kilobytes por segundo", r"\bMB/s\b": "megabytes por segundo",
    r"\bGB\b": "gigabytes", r"\bMB\b": "megabytes", r"(?<=\d)\s?ms\b": " milissegundos",
    r"\bURL\b": "endereço",
}


def clean_for_speech(text: str) -> str:
    """Prepara o texto para soar natural quando lido em voz alta."""
    text = re.sub(r"<think>.*?</think>", " ", text or "", flags=re.S | re.I)
    text = re.sub(r"```.*?```", " (trecho de código omitido) ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"https?://\S+", " link ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)      # links markdown
    text = re.sub(r"[*_#>|~]+", " ", text)                      # marcação
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)         # marcadores de lista
    text = re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", "", text)  # emojis
    text = re.sub(r"([A-Za-z]:\\[^\s,;]+)", lambda m: PureWindowsPath(m.group(1)).name or "a pasta", text)  # caminhos
    for pattern, spoken in _SPOKEN.items():
        text = re.sub(pattern, spoken, text)
    text = re.sub(r"\n+", ". ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\.\s*\.", ".", text)
    if len(text) > MAX_CHARS:
        cut = text[:MAX_CHARS]
        text = cut[: cut.rfind(".") + 1] or cut
    return text


# ---------------------------------------------------------------- motores
async def _edge(text: str, voice: str, rate: str, pitch: str) -> bytes:
    try:
        import edge_tts
    except ImportError as exc:
        raise TTSUnavailable("Pacote edge-tts não instalado (rode install.bat).") from exc
    audio = bytearray()
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            audio.extend(chunk["data"])
    if not audio:
        raise TTSUnavailable("A voz neural online não retornou áudio.")
    return bytes(audio)


def _has_piper_package() -> bool:
    try:
        import piper  # noqa: F401
        return True
    except ImportError:
        return False


class PiperEngine:
    """Vozes neurais locais (Piper). Cada modelo é carregado uma única vez."""

    def __init__(self, models_dir: Path, default_voice: str = "faber", custom_model: Path | None = None):
        self.models_dir = models_dir
        self.default_voice = default_voice
        self.custom_model = custom_model
        self._voices: dict[str, object] = {}
        self._errors: dict[str, str] = {}
        self.downloads: dict[str, dict] = {}

    # Compatibilidade com a versão anterior (um único modelo)
    @property
    def model_path(self) -> Path:
        return self.path_for(self.default_voice)

    def path_for(self, voice_id: str) -> Path:
        if voice_id == "custom" and self.custom_model:
            return self.custom_model
        return self.models_dir / f"pt_BR-{voice_id}-medium.onnx"

    def is_installed(self, voice_id: str) -> bool:
        p = self.path_for(voice_id)
        return p.is_file() and Path(f"{p}.json").is_file()

    def installed_voices(self) -> list[str]:
        ids = [v["id"] for v in LOCAL_VOICES if self.is_installed(v["id"])]
        if self.custom_model and self.is_installed("custom"):
            ids.append("custom")
        return ids

    @property
    def installed(self) -> bool:
        return _has_piper_package() and bool(self.installed_voices())

    def resolve(self, voice_id: str | None) -> str | None:
        installed = self.installed_voices()
        if voice_id in installed:
            return voice_id
        if self.default_voice in installed:
            return self.default_voice
        return installed[0] if installed else None

    def catalog(self) -> list[dict]:
        out = []
        for v in LOCAL_VOICES:
            out.append({**v, "installed": self.is_installed(v["id"]), "download": self.downloads.get(v["id"])})
        if self.custom_model:
            out.append({"id": "custom", "name": self.custom_model.stem, "gender": "-", "note": "Modelo personalizado",
                        "installed": self.is_installed("custom"), "download": None})
        return out

    def status(self) -> dict:
        has_pkg = _has_piper_package()
        installed = self.installed_voices()
        if not has_pkg:
            reason = "Pacote piper-tts não instalado. Rode install.bat."
        elif not installed:
            reason = "Nenhuma voz local baixada. Baixe uma em Configurações → Voz."
        else:
            reason = next(iter(self._errors.values()), None)
        return {
            "available": has_pkg and bool(installed) and not self._errors,
            "package": has_pkg,
            "installed": installed,
            "model": self.path_for(self.resolve(None) or self.default_voice).name,
            "reason": reason,
        }

    def _load(self, voice_id: str):
        if voice_id not in self._voices:
            from piper import PiperVoice

            try:
                self._voices[voice_id] = PiperVoice.load(str(self.path_for(voice_id)))
                self._errors.pop(voice_id, None)
            except Exception as exc:
                self._errors[voice_id] = f"Falha ao carregar a voz local {voice_id}: {exc}"
                raise TTSUnavailable(self._errors[voice_id]) from exc
        return self._voices[voice_id]

    def synthesize(self, text: str, rate_percent: int, voice_id: str | None = None) -> bytes:
        if not _has_piper_package():
            raise TTSUnavailable("Pacote piper-tts não instalado. Rode install.bat.")
        chosen = self.resolve(voice_id)
        if chosen is None:
            raise TTSUnavailable("Nenhuma voz local baixada.")
        voice = self._load(chosen)
        # length_scale > 1 fala mais devagar; 0.95 deixa o ritmo um pouco mais vivo que o padrão.
        length_scale = max(0.6, min(1.6, 0.95 / (1 + rate_percent / 100)))
        buf = io.BytesIO()
        try:
            from piper import SynthesisConfig  # piper-tts >= 1.3

            cfg = SynthesisConfig(length_scale=length_scale, noise_scale=0.6, noise_w_scale=0.75)
            chunks = list(voice.synthesize(text, syn_config=cfg))
            if not chunks:
                return b""
            first = chunks[0]
            with wave.open(buf, "wb") as wav:
                wav.setframerate(first.sample_rate)
                wav.setsampwidth(first.sample_width)
                wav.setnchannels(first.sample_channels)
                for c in chunks:
                    wav.writeframes(c.audio_int16_bytes)
        except ImportError:  # piper-tts 1.2 (API antiga)
            with wave.open(buf, "wb") as wav:
                voice.synthesize(text, wav, length_scale=length_scale, sentence_silence=0.15)
        return buf.getvalue()

    async def download(self, voice_id: str) -> None:
        """Baixa uma voz local do repositório oficial do Piper, com retomada automática."""
        if voice_id not in {v["id"] for v in LOCAL_VOICES}:
            raise ValueError("Voz local desconhecida.")
        from app.core.downloader import download

        state = {"state": "downloading", "progress": 0.0, "error": None}
        self.downloads[voice_id] = state
        target = self.path_for(voice_id)
        try:
            base = f"{PIPER_BASE_URL}/{voice_id}/medium/{target.name}"
            await asyncio.to_thread(download, base + ".json", Path(f"{target}.json"), {}, 100)
            await asyncio.to_thread(download, base, target, state, 1_000_000)
            state.update(state="done", progress=1.0)
            self._voices.pop(voice_id, None)
            self._errors.pop(voice_id, None)
        except Exception as exc:
            state.update(state="error", error=str(exc))
            raise


# ----------------------------------------------------------------- serviço
@dataclass
class SpeechResult:
    audio: bytes
    mime: str
    engine: str


@dataclass
class TTSService:
    piper: PiperEngine
    engine: Engine = "auto"
    cache_size: int = 48
    _cache: OrderedDict = field(default_factory=OrderedDict)
    last_engine: str | None = None
    last_error: str | None = None
    edge_failures: int = 0
    edge_cooldown_until: float = 0.0

    def status(self) -> dict:
        return {
            "engine": self.engine,
            "last_engine": self.last_engine,
            "last_error": self.last_error,
            "edge": {"cooling_down": time.time() < self.edge_cooldown_until},
            "piper": self.piper.status(),
        }

    async def synthesize(self, text: str, voice: str, rate: int = 0, pitch: int = 0,
                         engine: Engine | None = None, local_voice: str | None = None) -> SpeechResult | None:
        text = clean_for_speech(text)
        if not text:
            return None
        engine = engine or self.engine
        key = (text, voice, rate, pitch, engine, local_voice)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        errors: list[str] = []
        result: SpeechResult | None = None

        use_edge = engine in ("auto", "edge") and (engine == "edge" or time.time() >= self.edge_cooldown_until)
        if use_edge:
            for attempt in range(2):
                try:
                    audio = await asyncio.wait_for(_edge(text, voice, format_rate(rate), format_pitch(pitch)), timeout=15)
                    result = SpeechResult(audio, "audio/mpeg", "edge")
                    self.edge_failures = 0
                    break
                except Exception as exc:  # 403/limite, rede, pacote ausente…
                    errors.append(f"Edge: {exc}")
                    if attempt == 0:
                        await asyncio.sleep(0.5)
            if result is None:
                self.edge_failures += 1
                # Após falhas seguidas, dá um descanso ao serviço online e usa a voz local direto.
                if self.edge_failures >= 2:
                    self.edge_cooldown_until = time.time() + 120

        if result is None and engine in ("auto", "piper"):
            try:
                audio = await asyncio.to_thread(self.piper.synthesize, text, rate, local_voice)
                if audio:
                    result = SpeechResult(audio, "audio/wav", "piper")
            except Exception as exc:
                errors.append(f"Piper: {exc}")

        if result is None:
            self.last_error = " | ".join(errors) or "Nenhum motor de voz disponível."
            log.warning("Falha na síntese de voz: %s", self.last_error)
            raise TTSUnavailable(self.last_error)

        self.last_engine = result.engine
        self.last_error = "; ".join(errors) if errors else None
        if len(text) <= 300:  # frases curtas e repetidas ("À sua disposição") ficam em cache
            self._cache[key] = result
            if len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return result
