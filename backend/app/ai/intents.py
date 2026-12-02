"""Comandos diretos, entendidos sem passar pela IA.

"Jarvis, abrir Spotify", "abre o Chrome e o Discord", "fecha o Spotify",
"abre o YouTube". São reconhecidos por padrões em português e executados na
hora pelas mesmas ferramentas seguras da IA (com validação, permissões e
auditoria). Funciona mesmo sem IA configurada e é instantâneo.

Tudo o que não se encaixa aqui segue para a IA normalmente.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from app.core.assistant import get_name, strip_wake

RunTool = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]

_OPEN_VERBS = (
    r"abr[ea]|abrir|abra|abre ai|inicia|iniciar|inicie|executa|executar|execute|roda|rodar|rode|"
    r"lanca|lancar|liga|ligar|ligue|bota|coloca|poe|carrega|carregar|entra no|entra na|entrar no|entrar na|vai no|vai na|acessa|acessar|acesse"
)
_CLOSE_VERBS = r"fecha|fechar|feche|encerra|encerrar|encerre|finaliza|finalizar|finalize|sai do|sai da|sair do|sair da|desliga o|desliga a|mata|matar"

_POLITE = r"(?:por favor|pra mim|para mim|ai|agora|rapidinho|rapido|ja)"
_ARTICLE = r"(?:(?:o|a|os|as|meu|minha|meus|minhas|um|uma)\s+)?"

_OPEN = re.compile(
    rf"^(?:(?:voce )?(?:pode|consegue|poderia|quero que voce|preciso que voce)\s+)?(?:{_POLITE}\s+)?"
    rf"(?:{_OPEN_VERBS})\s+{_ARTICLE}(?P<target>.+?)(?:\s+{_POLITE})*$"
)
_CLOSE = re.compile(
    rf"^(?:(?:voce )?(?:pode|consegue|poderia)\s+)?(?:{_POLITE}\s+)?"
    rf"(?:{_CLOSE_VERBS})\s+{_ARTICLE}(?P<target>.+?)(?:\s+{_POLITE})*$"
)
_FORCE = re.compile(r"\b(trav(ou|ado|ada)|forc(a|ar|ando|ado)|na marra|nao responde)\b")

# Sites conhecidos (usados se não houver aplicativo instalado com esse nome).
SITES: dict[str, tuple[str, str]] = {
    "youtube": ("YouTube", "https://www.youtube.com"),
    "google": ("Google", "https://www.google.com"),
    "gmail": ("Gmail", "https://mail.google.com"),
    "netflix": ("Netflix", "https://www.netflix.com"),
    "instagram": ("Instagram", "https://www.instagram.com"),
    "facebook": ("Facebook", "https://www.facebook.com"),
    "twitter": ("X", "https://x.com"),
    "x": ("X", "https://x.com"),
    "github": ("GitHub", "https://github.com"),
    "linkedin": ("LinkedIn", "https://www.linkedin.com"),
    "whatsapp": ("WhatsApp Web", "https://web.whatsapp.com"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com"),
    "twitch": ("Twitch", "https://www.twitch.tv"),
    "g1": ("g1", "https://g1.globo.com"),
    "mercado livre": ("Mercado Livre", "https://www.mercadolivre.com.br"),
    "google drive": ("Google Drive", "https://drive.google.com"),
    "drive": ("Google Drive", "https://drive.google.com"),
    "maps": ("Google Maps", "https://maps.google.com"),
    "google maps": ("Google Maps", "https://maps.google.com"),
    "tradutor": ("Google Tradutor", "https://translate.google.com"),
}

# Alvos que não são aplicativos: deixa para outros tratadores (painel) ou para a IA (pastas, arquivos…).
_NOT_APPS = re.compile(r"^(painel|dashboard|hud|pasta|arquivo|documento|projeto|rotina|ambiente|site|pagina|link|aba|janela)\b")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class Intent:
    action: str            # "open" | "close"
    targets: list[str]
    force: bool = False


def parse(text: str) -> Intent | None:
    t = _norm(text)
    t = strip_wake(t)
    if not t or len(t) > 120:
        return None
    for action, pattern in (("close", _CLOSE), ("open", _OPEN)):
        m = pattern.match(t)
        if not m:
            continue
        raw = m.group("target").strip()
        force = action == "close" and bool(_FORCE.search(t))
        raw = re.sub(r"\b(que )?(travou|esta travado|ta travado|nao responde|na marra|a forca|forcado)\b.*$", "", raw).strip()
        raw = re.sub(r"\s+(aplicativo|app|programa)$", "", raw)
        raw = re.sub(r"^(aplicativo|app|programa|o app|o programa)\s+(do |da |de )?", "", raw)
        if not raw or _NOT_APPS.match(raw):
            return None
        targets = [re.sub(rf"^{_ARTICLE}", "", p).strip() for p in re.split(r"\s*(?:,|\be\b|\btambem\b)\s*", raw)]
        targets = [x for x in targets if x and len(x) <= 40]
        if not targets or len(targets) > 4:
            return None
        return Intent(action, targets, force)
    return None


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]


async def execute(intent: Intent, run_tool: RunTool) -> str | None:
    """Executa o comando e devolve a resposta falada. None = não entendi, deixe a IA tentar."""
    opened, sent, missing, ambiguous, problems = [], [], [], [], []

    for target in intent.targets:
        if intent.action == "open":
            out = await run_tool("open_app", {"name": target})
            data = out.get("data") or {}
            if out.get("ok") and data.get("opened"):
                (opened if data.get("verified") else sent).append(data["opened"])
                continue
            site = SITES.get(target)
            if site:
                res = await run_tool("open_website", {"url": site[1]})
                if res.get("ok"):
                    opened.append(site[0])
                    continue
            if out.get("ok") and data.get("ambiguous"):
                ambiguous.append((target, data.get("candidates", [])[:3]))
            elif out.get("ok"):
                missing.append(target)
            else:
                problems.append(out.get("error", "erro desconhecido"))
        else:
            tool = "force_close_app" if intent.force else "close_app"
            out = await run_tool(tool, {"app": target})
            data = out.get("data") or {}
            if not out.get("ok"):
                problems.append(out.get("error", "erro desconhecido"))
            elif intent.force:
                (opened if data.get("killed") else missing).append(target)
            elif data.get("closed"):
                opened.append(target)
            elif data.get("still_open"):
                sent.append(target)
            else:
                missing.append(target)

    if not (opened or sent or ambiguous or problems) and missing and intent.action == "open":
        return None  # nada reconhecido: a IA pode entender melhor

    parts: list[str] = []
    if intent.action == "open":
        if opened:
            parts.append(f"Pronto, {_join(opened)} {'aberto' if len(opened) == 1 else 'abertos'}.")
        if sent:
            parts.append(f"Pedi para abrir {_join(sent)}; deve aparecer em instantes.")
        if missing:
            parts.append(f"Não encontrei {_join(missing)} instalado neste computador.")
    else:
        if opened:
            parts.append(f"{_join(opened).capitalize()} {'encerrado' if intent.force else 'fechado'}.")
        if sent:
            parts.append(f"Pedi para fechar {_join(sent)}, mas ainda está aberto. Talvez esteja pedindo para salvar. "
                         "Se travou, diga: " + get_name() + ", fecha o " + sent[0] + " que travou.")
        if missing:
            parts.append(f"Não encontrei {_join(missing)} aberto.")
    for target, cands in ambiguous:
        parts.append(f"Encontrei mais de um para {target}: {_join(cands)}. Qual deles?" if cands else f"Não tenho certeza de qual {target} abrir.")
    for p in problems:
        if "nao confirmad" in _norm(p):
            parts.append("Tudo bem, não encerrei nada.")
        elif "apenas no windows" in p.lower():
            parts.append("Abrir e fechar programas só funciona no Windows.")
        else:
            parts.append(f"Não consegui: {p}")
    return " ".join(parts) or None
