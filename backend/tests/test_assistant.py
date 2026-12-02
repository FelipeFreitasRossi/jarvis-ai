import asyncio

import pytest

from app.ai import intents, skills
from app.ai.routing import is_conversational
from app.core import assistant


def test_default_name_is_jarvis():
    assert assistant.get_name() == "Jarvis"
    assert assistant.strip_wake("jarvis abre o spotify") == "abre o spotify"
    assert assistant.strip_wake("jarbas abre o spotify") == "abre o spotify"


def test_set_name_persists_and_validates(tmp_path):
    assert assistant.set_name("  vega ") == "Vega"
    assistant._state["name"] = None
    assert assistant.get_name() == "Vega"
    for bad in ["", "x", "R2D2", "a" * 30, "nome!"]:
        with pytest.raises(ValueError):
            assistant.set_name(bad)


def test_env_name(monkeypatch):
    monkeypatch.setenv("JARVIS_ASSISTANT_NAME", "Atlas")
    assert assistant.get_name() == "Atlas"
    assert "atlas" in assistant.wake_words()


@pytest.fixture
def orion():
    assistant.set_name("Orion")


@pytest.mark.parametrize("text", ["orion abre o spotify", "ok orion abre o spotify", "orium abre o spotify",
                                  "jarvis abre o spotify", "abre o spotify"])
def test_strip_wake(orion, text):
    assert assistant.strip_wake(text) == "abre o spotify"


def test_wake_follows_new_name():
    assistant.set_name("Nexus")
    assert assistant.strip_wake("nexus abre o chrome") == "abre o chrome"
    assert assistant.strip_wake("jarvis abre o chrome") == "abre o chrome"
    assert assistant.strip_wake("orion abre o chrome") == "orion abre o chrome"


def test_intents_with_name(orion):
    assert intents.parse("Orion, abrir Spotify") is not None
    assert intents.parse("Jarvis, abrir Spotify") is not None


def test_routing_with_name(orion):
    assert is_conversational("Orion, o que é um buraco negro?")


def _ask(text):
    async def run_tool(name, args):
        return {"ok": True}
    return asyncio.run(skills.handle(text, run_tool))


def test_identity_and_wake_replies(orion):
    assert "Orion" in _ask("Orion, qual é o seu nome?")
    assert _ask("Orion") in ["À sua disposição.", "Pois não?", "Estou aqui."]
    assert _ask("bom dia Orion")
    assert _ask("valeu Orion") in ["Sempre à disposição.", "Disponha.", "Às ordens."]


def test_persona_uses_name():
    assert __import__("app.ai.persona", fromlist=["x"]).system_prompt([]).startswith("Você é o Jarvis")
    assistant.set_name("Orion")
    from app.ai.persona import system_prompt

    assert system_prompt([]).startswith("Você é o Orion")
