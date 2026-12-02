import pytest
"""Configuração comum: banco isolado em diretório temporário e sem API key."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="jarvis-test-")
os.environ["JARVIS_DATABASE_URL"] = f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"
os.environ["OPENAI_API_KEY"] = ""
os.environ["OPENAI_BASE_URL"] = ""
# Testes usam o provedor externo sem chave (comportamento determinístico, sem baixar modelo).
os.environ["JARVIS_AI_PROVIDER"] = "openai"
os.environ["JARVIS_ALLOWED_DIRS"] = _TMP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def _assistant_name(tmp_path, monkeypatch):
    """Cada teste começa com o nome padrão e sem tocar em data/assistant.json."""
    from app.core import assistant

    monkeypatch.setattr(assistant, "_FILE", tmp_path / "assistant.json")
    monkeypatch.delenv("JARVIS_ASSISTANT_NAME", raising=False)
    assistant._state["name"] = None
    yield
    assistant._state["name"] = None
