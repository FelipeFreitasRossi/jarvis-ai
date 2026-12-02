import asyncio
import time

import pytest

from app.ai.skills import CATALOG, handle, safe_eval, words_to_numbers


def fake_tools(calls):
    data = {
        "open_app": {"opened": "App", "verified": True},
        "close_app": {"closed": ["App"], "still_open": []},
        "force_close_app": {"killed": 1},
        "window_action": {"done": True},
        "media_control": {"done": True},
        "set_volume": {"done": True},
        "set_reminder": {"id": "x", "due": "15:00:00", "kind": "lembrete", "text": ""},
        "list_reminders": [{"due": time.time() + 600, "kind": "timer", "text": ""}],
        "cancel_reminder": {"cancelled": 1},
        "web_search": {"opened": "url", "verified": True},
        "open_website": {"opened": "url", "verified": True},
        "open_user_folder": {"opened": "C:/Users/x/Downloads", "verified": True},
        "show_desktop": {"done": True},
        "get_system_status": {"cpu": {"percent": 18}, "memory": {"percent": 42}, "disk": {"percent": 61}},
        "get_disks": [{"mount": "C:\\", "free_gb": 182}],
        "check_connectivity": {"internet": True, "latency_ms": 23},
        "list_top_processes": [{"name": "chrome.exe", "cpu_percent": 12.5, "memory_mb": 830}],
        "lock_screen": {"done": True},
        "power_action": {"done": True},
        "cancel_power_action": {"done": True},
    }

    async def run(name, args):
        calls.append((name, args))
        return {"ok": True, "data": data[name]}
    return run


def ask(text):
    calls = []
    reply = asyncio.run(handle(text, fake_tools(calls)))
    return reply, calls


# Frases que de propósito ficam com a IA ou com a interface.
FOR_AI_OR_UI = {"Jarvis, me conta uma curiosidade", "Jarvis, me explica o que é inteligência artificial",
                "Jarvis, aparecer painel", "Jarvis, esconder painel", "Jarvis, para (interrompe a fala)"}


@pytest.mark.parametrize("phrase", [e for cat in CATALOG for e in cat["examples"] if e not in FOR_AI_OR_UI])
def test_every_catalog_example_is_understood(phrase):
    reply, _ = ask(phrase)
    assert reply, f"Não entendeu: {phrase}"


@pytest.mark.parametrize("phrase", sorted(FOR_AI_OR_UI))
def test_open_questions_go_to_ai(phrase):
    reply, calls = ask(phrase)
    assert reply is None and calls == []


@pytest.mark.parametrize("text,tool,args", [
    ("Jarvis, pausa", "media_control", {"action": "play_pause"}),
    ("Jarvis, próxima música", "media_control", {"action": "next"}),
    ("pula", "media_control", {"action": "next"}),
    ("Jarvis, música anterior", "media_control", {"action": "previous"}),
    ("Jarvis, mudo", "media_control", {"action": "mute"}),
    ("Jarvis, aumenta o volume", "media_control", {"action": "volume_up", "steps": 5}),
    ("Jarvis, abaixa muito o volume", "media_control", {"action": "volume_down", "steps": 10}),
    ("Jarvis, volume em 40", "set_volume", {"level": 40}),
    ("coloca o volume em cinquenta", "set_volume", {"level": 50}),
    ("Jarvis, pesquisa receita de bolo de cenoura", "web_search", {"query": "receita de bolo de cenoura", "site": "google"}),
    ("pesquisa no youtube aula de python", "web_search", {"query": "aula de python", "site": "youtube"}),
    ("toca lo fi no youtube", "web_search", {"query": "lo fi", "site": "youtube"}),
    ("Jarvis, abre a pasta Downloads", "open_user_folder", {"name": "downloads"}),
    ("abre meus documentos", "open_user_folder", {"name": "documentos"}),
    ("abre a área de trabalho", "open_user_folder", {"name": "area de trabalho"}),
    ("Jarvis, minimiza tudo", "show_desktop", {}),
    ("Jarvis, alterna para o VS Code", "window_action", {"app": "Visual Studio Code", "action": "focus"}),
    ("minimiza o chrome", "window_action", {"app": "chrome", "action": "minimize"}),
    ("Jarvis, bloqueia a tela", "lock_screen", {}),
    ("Jarvis, desliga o computador", "power_action", {"action": "shutdown", "delay_seconds": 30}),
    ("reinicia o pc", "power_action", {"action": "restart", "delay_seconds": 30}),
    ("Jarvis, cancela o desligamento", "cancel_power_action", {}),
    ("abrir spotify", "open_app", {"name": "spotify"}),
])
def test_routes_to_right_tool(text, tool, args):
    reply, calls = ask(text)
    assert reply and calls and calls[0] == (tool, args), (reply, calls)


def test_reminder_with_text_and_minutes():
    reply, calls = ask("Jarvis, me lembra de beber água em 20 minutos")
    name, args = calls[0]
    assert name == "set_reminder" and args["in_seconds"] == 1200 and args["text"] == "beber agua" and args["kind"] == "lembrete"
    assert "beber agua" in reply


def test_reminder_words_and_half_hour():
    _, calls = ask("me avisa daqui a meia hora para tirar o bolo do forno")
    assert calls[0][1]["in_seconds"] == 1800 and calls[0][1]["text"] == "tirar o bolo do forno"
    _, calls = ask("timer de vinte e cinco minutos")
    assert calls[0][1] == {"text": "", "in_seconds": 1500, "kind": "timer"}


def test_reminder_at_clock_time():
    _, calls = ask("Jarvis, me lembra às 15h de ligar pro João")
    args = calls[0][1]
    assert args["text"] == "ligar pro joao" and 0 < args["in_seconds"] <= 24 * 3600


def test_reminder_without_time_asks():
    reply, calls = ask("me lembra de comprar pão")
    assert "Para quando" in reply and calls == []


def test_system_status_is_spoken_naturally():
    reply, _ = ask("Jarvis, como está meu computador?")
    assert reply.startswith("O processador está em 18 por cento") and "Tudo dentro do normal" in reply


def test_time_and_date():
    assert ask("que horas são")[0].startswith("São ")
    assert "Hoje é" in ask("Jarvis, que dia é hoje?")[0]


@pytest.mark.parametrize("text,expected", [
    ("quanto é 15 vezes 32", "Dá 480."),
    ("quanto é 10 mais 5 dividido por 2", "Dá 12,5."),
    ("quanto é 20% de 150", "20 por cento de 150 é 30."),
    ("quanto é a raiz de 144", "A raiz quadrada de 144 é 12."),
    ("calcula 2 elevado a 10", "Dá 1.024."),
    ("quanto é dez dividido por zero", "Não dá para dividir por zero."),
])
def test_calculator(text, expected):
    assert ask(text)[0] == expected


def test_safe_eval_rejects_code():
    for bad in ["__import__('os')", "2**999999", "open('x')", "[1,2]"]:
        with pytest.raises(Exception):
            safe_eval(bad)


def test_small_talk():
    assert "operacional" in ask("Bom dia, Jarvis")[0]
    assert ask("Obrigado, Jarvis")[0] in ("Sempre à disposição.", "Disponha.", "Às ordens.")
    assert "Jarvis" in ask("Jarvis, quem é você?")[0]
    assert "aba Comandos" in ask("Jarvis, o que você sabe fazer?")[0]
    assert ask("Jarvis")[0] in ("À sua disposição.", "Pois não?", "Estou aqui.")


def test_words_to_numbers():
    assert words_to_numbers("vinte e cinco minutos") == "25 minutos"
    assert words_to_numbers("meia hora") == "30 minutos"


def test_desligar_computador_is_not_treated_as_closing_an_app():
    _, calls = ask("desliga o computador")
    assert calls[0][0] == "power_action"


def test_show_desktop_vs_open_desktop_folder():
    assert ask("Jarvis, mostra a área de trabalho")[1][0][0] == "show_desktop"
    assert ask("abre a área de trabalho")[1][0][0] == "open_user_folder"


def test_tomorrow_reminder():
    reply, calls = ask("me lembra amanhã às 9h de pagar a conta")
    args = calls[0][1]
    assert args["text"] == "pagar a conta" and args["in_seconds"] > 3600
    assert "Amanhã a que horas" in ask("me lembra amanhã de pagar a conta")[0]


def test_play_music_phrase():
    assert ask("toca uma música")[1][0] == ("media_control", {"action": "play_pause"})


def test_missing_tool_falls_through_to_ai():
    async def run(name, args):
        return {"ok": False, "error": f"Ferramenta desconhecida: {name}"}
    assert asyncio.run(handle("como está meu computador?", run)) is None
