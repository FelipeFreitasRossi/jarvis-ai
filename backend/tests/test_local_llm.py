import asyncio
import json
import tempfile
from pathlib import Path

from app.ai.local_llm import MODELS, EmbeddedChatClient, LocalLLM, build_prompt, parse_output

TOOLS = [
    {"type": "function", "function": {"name": "open_app", "description": "Abre um app",
                                      "parameters": {"type": "object", "title": "X", "properties": {"name": {"type": "string", "title": "Name", "description": "nome"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "get_system_status", "description": "Status", "parameters": {"type": "object", "properties": {}}}},
]


def test_prompt_has_chatml_tools_and_time_at_the_end():
    msgs = [
        {"role": "system", "content": "Você é o JARVIS.\n\nData e hora atuais: terça-feira, 01/12/2026 17:00."},
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": "Olá!"},
        {"role": "user", "content": "abre o spotify"},
    ]
    p = build_prompt(msgs, TOOLS)
    assert p.startswith("<|im_start|>system\nVocê é o JARVIS.")
    assert "<tools>" in p and '"name": "open_app"' in p and '"title"' not in p   # esquema enxuto
    assert p.endswith("<|im_start|>assistant\n")
    system_part = p.split("<|im_end|>")[0]
    assert "Data e hora" not in system_part                    # prefixo estável para o cache
    assert "abre o spotify\n\n(Data e hora atuais" in p        # hora vai junto da última pergunta
    assert p.count("Data e hora") == 1


def test_prompt_is_identical_prefix_across_turns():
    sys_msg = {"role": "system", "content": "JARVIS\n\nData e hora atuais: 17:00."}
    a = build_prompt([sys_msg, {"role": "user", "content": "um"}], TOOLS)
    b = build_prompt([{**sys_msg, "content": "JARVIS\n\nData e hora atuais: 17:05."}, {"role": "user", "content": "dois"}], TOOLS)
    assert a.split("<|im_start|>user")[0] == b.split("<|im_start|>user")[0]


def test_tool_calls_and_responses_are_rendered():
    msgs = [
        {"role": "system", "content": "S"},
        {"role": "user", "content": "como está o pc"},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "1", "type": "function", "function": {"name": "get_system_status", "arguments": "{}"}},
        ]},
        {"role": "tool", "tool_call_id": "1", "content": '{"ok": true}'},
    ]
    p = build_prompt(msgs, TOOLS)
    assert '<tool_call>\n{"name": "get_system_status", "arguments": {}}\n</tool_call>' in p
    assert '<|im_start|>user\n<tool_response>\n{"ok": true}\n</tool_response><|im_end|>' in p


def test_parse_output_extracts_calls_and_text():
    out = parse_output('Vou abrir.\n<tool_call>\n{"name": "open_app", "arguments": {"name": "Spotify"}}\n</tool_call>', {"open_app"})
    assert out["content"] == "Vou abrir."
    assert out["tool_calls"][0]["name"] == "open_app"
    assert json.loads(out["tool_calls"][0]["arguments"]) == {"name": "Spotify"}


def test_parse_output_ignores_unknown_or_broken_calls():
    out = parse_output('<tool_call>{"name": "rm_rf", "arguments": {}}</tool_call><tool_call>{quebrado}</tool_call>Ok.', {"open_app"})
    assert out["tool_calls"] == [] and out["content"] == "Ok."


class FakeLLM:
    n_ctx = 400
    max_tokens = 50

    def __init__(self, reply):
        self.reply = reply
        self.prompts = []

    def count_tokens(self, text):
        return len(text) // 4

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.reply


def test_embedded_client_returns_engine_format_and_trims_history():
    llm = FakeLLM('<tool_call>{"name": "open_app", "arguments": {"name": "chrome"}}</tool_call>')
    client = EmbeddedChatClient(llm, ctx_margin=0)
    history = [{"role": "system", "content": "S"}] + [{"role": "user", "content": "x" * 300}] * 6 + [{"role": "user", "content": "abre o chrome"}]
    out = asyncio.run(client.complete(history, TOOLS))
    assert out["tool_calls"][0]["name"] == "open_app"
    assert "abre o chrome" in llm.prompts[0]
    assert llm.prompts[0].count("x" * 300) < 6           # histórico antigo foi cortado


def test_catalog_and_status_without_model():
    d = Path(tempfile.mkdtemp())
    llm = LocalLLM(d)
    cat = llm.catalog()
    assert [m["id"] for m in cat] == [m["id"] for m in MODELS] and not any(m["installed"] for m in cat)
    st = llm.status()
    assert st["available"] is False and st["model"] is None and st["reason"]


def test_active_model_falls_back_to_any_installed():
    d = Path(tempfile.mkdtemp())
    small = d / MODELS[1]["file"]
    with small.open("wb") as fh:          # arquivo esparso grande o bastante para contar como baixado
        fh.truncate(150_000_000)
    llm = LocalLLM(d, model_id="qwen2.5-3b")
    assert llm.active_model() == "qwen2.5-1.5b"
    assert next(m for m in llm.catalog() if m["id"] == "qwen2.5-1.5b")["active"] is True


def test_import_from_downloads_moves_model():
    downloads = Path(tempfile.mkdtemp())
    with (downloads / MODELS[0]["file"]).open("wb") as fh:
        fh.truncate(150_000_000)
    models = Path(tempfile.mkdtemp()) / "models"
    llm = LocalLLM(models)
    assert llm.import_from([downloads, Path("/nao/existe")]) == MODELS[0]["id"]
    assert llm.is_installed(MODELS[0]["id"]) and not (downloads / MODELS[0]["file"]).exists()
    assert LocalLLM(models).import_from([downloads]) is None


def test_catalog_includes_url_for_browser_download():
    assert all(m["url"].startswith("https://huggingface.co/") for m in LocalLLM(Path(tempfile.mkdtemp())).catalog())


def test_tool_call_filter_handles_tag_split_across_pieces():
    from app.ai.local_llm import _ToolCallFilter

    out = []
    f = _ToolCallFilter(out.append)
    for piece in ["Vou ", "verificar. <to", "ol_ca", 'll>{"name": "x"}</tool_call>', " depois"]:
        f.feed(piece)
    f.close()
    assert "".join(out) == "Vou verificar. "


def test_is_conversational():
    from app.ai.routing import is_conversational

    for q in ["Jarvis, o que é inteligência artificial?", "me explica como funciona a internet", "quem foi Santos Dumont",
              "por que o céu é azul", "me conta uma curiosidade", "escreve um poema sobre o mar", "o que é um computador quântico"]:
        assert is_conversational(q), q
    for q in ["abre o spotify e me explica", "o que está pesando no computador", "pesquisa o que é python",
              "como está a memória ram", "Jarvis, me lembra de estudar", "por que meu computador está lento", "me explica por que minha internet caiu"]:
        assert not is_conversational(q), q
