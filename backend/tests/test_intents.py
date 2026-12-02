import asyncio

import pytest

from app.ai.intents import execute, parse


@pytest.mark.parametrize("text,targets", [
    ("Jarvis, abrir Spotify", ["spotify"]),
    ("jarvis abre o spotify", ["spotify"]),
    ("Abra o Spotify, por favor", ["spotify"]),
    ("Jarvis, pode abrir o Chrome pra mim?", ["chrome"]),
    ("abre o chrome e o discord", ["chrome", "discord"]),
    ("Jarvis, abre o VS Code", ["vs code"]),
    ("inicia a calculadora", ["calculadora"]),
    ("Jarvis, executa o Steam", ["steam"]),
    ("abre o YouTube", ["youtube"]),
    ("Jarbas, abre o espotifai", ["espotifai"]),
    ("Jarvis, abre meu WhatsApp", ["whatsapp"]),
    ("Jarvis abre o aplicativo do Spotify", ["spotify"]),
    ("liga o spotify", ["spotify"]),
])
def test_open_commands(text, targets):
    intent = parse(text)
    assert intent is not None and intent.action == "open"
    assert intent.targets == targets


@pytest.mark.parametrize("text,targets,force", [
    ("Jarvis, fecha o Spotify", ["spotify"], False),
    ("fechar o chrome", ["chrome"], False),
    ("Jarvis, o chrome travou, fecha ele", None, None),
    ("fecha o chrome que travou", ["chrome"], True),
    ("encerra o discord", ["discord"], False),
])
def test_close_commands(text, targets, force):
    intent = parse(text)
    if targets is None:
        assert intent is None or intent.action == "close"
        return
    assert intent.action == "close" and intent.targets == targets and intent.force is force


@pytest.mark.parametrize("text", [
    "Jarvis, aparecer painel",           # tratado pela interface
    "abre minha pasta de projetos",      # pastas ficam com a IA
    "como está meu computador?",
    "Jarvis, me conta uma piada",
    "qual o clima hoje",
    "abre",
])
def test_not_direct_commands(text):
    assert parse(text) is None


def _runner(responses, calls):
    async def run(name, args):
        calls.append((name, args))
        return responses(name, args)
    return run


def test_execute_opens_verified_app():
    calls = []
    run = _runner(lambda n, a: {"ok": True, "data": {"opened": "Spotify", "verified": True}}, calls)
    reply = asyncio.run(execute(parse("Jarvis, abrir Spotify"), run))
    assert reply == "Pronto, Spotify aberto."
    assert calls == [("open_app", {"name": "spotify"})]


def test_execute_multiple_and_unverified():
    def resp(n, a):
        if a["name"] == "chrome":
            return {"ok": True, "data": {"opened": "Google Chrome", "verified": True}}
        return {"ok": True, "data": {"opened": "Discord", "verified": False}}
    reply = asyncio.run(execute(parse("abre o chrome e o discord"), _runner(resp, [])))
    assert "Google Chrome aberto" in reply and "Pedi para abrir Discord" in reply


def test_execute_falls_back_to_website():
    def resp(n, a):
        if n == "open_app":
            return {"ok": True, "data": {"opened": None, "found": False}}
        return {"ok": True, "data": {"opened": a["url"], "verified": True}}
    calls = []
    reply = asyncio.run(execute(parse("abre o youtube"), _runner(resp, calls)))
    assert reply == "Pronto, YouTube aberto."
    assert calls[-1] == ("open_website", {"url": "https://www.youtube.com"})


def test_unknown_app_goes_to_ai():
    run = _runner(lambda n, a: {"ok": True, "data": {"opened": None, "found": False}}, [])
    assert asyncio.run(execute(parse("abre o photoshop"), run)) is None


def test_ambiguous_asks_which():
    run = _runner(lambda n, a: {"ok": True, "data": {"opened": None, "ambiguous": True, "candidates": ["Visual Studio 2022", "Visual Studio Code"]}}, [])
    reply = asyncio.run(execute(parse("abre o visual studio"), run))
    assert "Qual deles" in reply and "Visual Studio Code" in reply


def test_force_close_uses_sensitive_tool_and_respects_denial():
    calls = []
    run = _runner(lambda n, a: {"ok": False, "error": "Ação não confirmada pelo usuário. Nada foi executado."}, calls)
    reply = asyncio.run(execute(parse("fecha o chrome que travou"), run))
    assert calls[0][0] == "force_close_app"
    assert reply == "Tudo bem, não encerrei nada."


def test_close_reports_still_open():
    run = _runner(lambda n, a: {"ok": True, "data": {"closed": [], "still_open": ["Bloco de Notas"]}}, [])
    reply = asyncio.run(execute(parse("fecha o bloco de notas"), run))
    assert "ainda está aberto" in reply
