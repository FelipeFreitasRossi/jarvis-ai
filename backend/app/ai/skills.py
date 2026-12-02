"""Repertório de comandos diretos do JARVIS (respostas instantâneas, sem IA).

Cada habilidade reconhece frases em português e executa ferramentas seguras
(com validação, permissões e auditoria). O que não for reconhecido aqui segue
para a IA. O catálogo (CATALOG) alimenta a aba "Comandos" da interface.
"""
from __future__ import annotations

import ast
import operator
import random
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable

from app.ai import intents
from app.ai.intents import _norm
from app.core.assistant import get_name, is_only_wake, strip_wake, wake_regex

RunTool = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]

# --------------------------------------------------------------- números
_UNITS = {
    "zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
    "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14, "quinze": 15,
    "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30, "quarenta": 40,
    "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100,
}


def words_to_numbers(text: str) -> str:
    """'vinte e cinco minutos' → '25 minutos'; 'meia hora' → '30 minutos'."""
    text = re.sub(r"\bmeia hora\b", "30 minutos", text)
    text = re.sub(r"\bhora e meia\b", "90 minutos", text)
    text = re.sub(r"\buma hora e meia\b", "90 minutos", text)

    def repl(m: re.Match) -> str:
        parts = [p for p in re.split(r"\s+e\s+|\s+", m.group(0)) if p]
        return str(sum(_UNITS[p] for p in parts))

    pattern = r"\b(?:" + "|".join(sorted(_UNITS, key=len, reverse=True)) + r")(?:\s+e\s+(?:" + "|".join(sorted(_UNITS, key=len, reverse=True)) + r"))?\b"
    return re.sub(pattern, repl, text)


# --------------------------------------------------------------- contexto
@dataclass
class Ctx:
    text: str           # frase original
    t: str              # normalizada, sem "Jarvis"
    run: RunTool


def _strip_wake(t: str) -> str:
    t = strip_wake(t)
    return re.sub(r"^(por favor|voce pode|voce poderia|pode|poderia|consegue)\s+", "", t).strip()


def _ok(out: dict) -> bool:
    return bool(out.get("ok"))


def _err(out: dict) -> str:
    e = out.get("error", "")
    if "apenas no Windows" in e:
        return "Isso só funciona no Windows."
    if "nao confirmad" in _norm(e):
        return "Tudo bem, cancelei."
    return f"Não consegui: {e}"


# --------------------------------------------------------------- habilidades
Skill = Callable[[Ctx], Awaitable[str | None]]
SKILLS: list[Skill] = []


def skill(fn: Skill) -> Skill:
    SKILLS.append(fn)
    return fn


@skill
async def power(c: Ctx) -> str | None:
    t = c.t
    if re.search(r"\b(cancela|cancelar|cancele|aborta|abortar)\b.*\b(desligamento|desligar|reinicio|reiniciar)\b", t):
        out = await c.run("cancel_power_action", {})
        return "Cancelado. O computador vai continuar ligado." if _ok(out) and out["data"].get("done") else "Não havia nenhum desligamento agendado."
    m = re.search(r"\b(desliga|desligar|desligue|reinicia|reiniciar|reinicie)\b\s+(o\s+)?(computador|pc|windows|maquina|sistema)\b", t)
    if not m:
        return None
    action = "restart" if m.group(1).startswith("reinici") else "shutdown"
    out = await c.run("power_action", {"action": action, "delay_seconds": 30})
    if not _ok(out):
        return _err(out)
    verb = "reiniciar" if action == "restart" else "desligar"
    return f"Certo. Vou {verb} o computador em 30 segundos. Para cancelar, diga: {get_name()}, cancela o desligamento."


@skill
async def lock(c: Ctx) -> str | None:
    if not re.search(r"\b(bloqueia|bloquear|bloqueie|trava|travar|trave)\b\s+(a\s+)?(tela|computador|pc)\b", c.t):
        return None
    out = await c.run("lock_screen", {})
    return "Tela bloqueada." if _ok(out) else _err(out)


@skill
async def music(c: Ctx) -> str | None:
    t = c.t
    actions = [
        (r"^(proxima|pula|pular|passa|avanca)( (musica|faixa|cancao))?$|^(proxima|pula a|pular a|passa a) (musica|faixa)", "next", "Próxima."),
        (r"^(volta|voltar|anterior)( (a )?(musica|faixa))?( anterior)?$|^musica anterior$", "previous", "Voltando."),
        (r"^(pausa|pausar|pause|para a musica|parar a musica|para de tocar|pausa a musica|pausa o video|pausa ai)$", "play_pause", "Pausado."),
        (r"^(toca|tocar|continua|continuar|despausa|play|solta o som|volta a tocar|bota|coloca)( (a |uma |um )?(musica|som|o video|video|ai))?$", "play_pause", "Tocando."),
        (r"\b(muta|mutar|mudo|silencia|silenciar|tira o som|desmuta|desmutar|ativa o som|liga o som)\b", "mute", None),
    ]
    for pattern, action, reply in actions:
        if re.search(pattern, t):
            out = await c.run("media_control", {"action": action})
            if not _ok(out):
                return _err(out)
            return reply or ("Som alternado." if "des" in t or "ativa" in t or "liga" in t else "Mudo.")
    return None


@skill
async def volume(c: Ctx) -> str | None:
    t = words_to_numbers(c.t)
    if "volume" not in t and not re.search(r"\b(mais alto|mais baixo|aumenta o som|abaixa o som|diminui o som)\b", t):
        return None
    m = re.search(r"\b(?:volume|som)\b(?:\s+(?:em|no|para|pra|a))?\s+(\d{1,3})\s*(?:%|por cento)?", t)
    if m and re.search(r"\b(coloca|poe|deixa|ajusta|muda|bota|volume em|volume no|volume para|volume pra)\b|^volume \d", t):
        level = min(100, int(m.group(1)))
        out = await c.run("set_volume", {"level": level})
        return f"Volume em {level} por cento." if _ok(out) else _err(out)
    if m and re.search(r"^(volume|som) \d", t):
        level = min(100, int(m.group(1)))
        out = await c.run("set_volume", {"level": level})
        return f"Volume em {level} por cento." if _ok(out) else _err(out)
    up = re.search(r"\b(aumenta|aumentar|aumente|sobe|subir|suba|mais alto|mais volume)\b", t)
    down = re.search(r"\b(abaixa|abaixar|abaixe|diminui|diminuir|diminua|baixa|baixar|mais baixo|menos volume)\b", t)
    if not (up or down):
        return None
    steps = 10 if re.search(r"\b(muito|bastante|bem)\b", t) else 5
    out = await c.run("media_control", {"action": "volume_up" if up else "volume_down", "steps": steps})
    if not _ok(out):
        return _err(out)
    return "Aumentei o volume." if up else "Abaixei o volume."


@skill
async def reminders(c: Ctx) -> str | None:
    t = words_to_numbers(c.t)
    if re.search(r"\b(cancela|cancelar|apaga|remove|desliga)\b.*\b(lembretes?|timers?|alarmes?|cronometro)\b", t):
        out = await c.run("cancel_reminder", {"all": bool(re.search(r"\b(todos|todas|tudo)\b", t))})
        n = (out.get("data") or {}).get("cancelled", 0)
        return f"Cancelei {n} {'aviso' if n == 1 else 'avisos'}." if n else "Não há lembretes pendentes."
    if re.search(r"\b(quais|que|meus|lista|listar|tenho)\b.*\b(lembretes|timers|alarmes)\b", t):
        out = await c.run("list_reminders", {})
        items = out.get("data") or []
        if not items:
            return "Você não tem lembretes pendentes."
        desc = []
        for r in items[:5]:
            when = datetime.fromtimestamp(r["due"]).strftime("%H:%M")
            desc.append(f"{r['kind']} às {when}" + (f" para {r['text']}" if r["text"] else ""))
        return f"Você tem {len(items)}: " + "; ".join(desc) + "."

    is_timer = re.search(r"\b(timer|temporizador|cronometro|contagem)\b", t)
    is_alarm = re.search(r"\b(alarme|desperta|despertador|me acorda)\b", t)
    is_rem = re.search(r"\b(me lembr[ae]|lembra[- ]me|lembrete|me avis[ae]|avisa[- ]me|me chama)\b", t)
    if not (is_timer or is_alarm or is_rem):
        return None

    unit_s = {"segundo": 1, "segundos": 1, "minuto": 60, "minutos": 60, "min": 60, "hora": 3600, "horas": 3600}
    seconds = 0
    for num, unit in re.findall(r"(\d+(?:[.,]\d+)?)\s*(segundos?|minutos?|min|horas?)\b", t):
        seconds += float(num.replace(",", ".")) * unit_s[unit]
    at_ts = None
    m_at = re.search(r"\b(?:as|para as|pras|a)\s+(\d{1,2})(?:\s*(?:h|horas?|:)\s*(\d{2})?)?(?:\s*(?:da|de)\s+(manha|tarde|noite))?\b", t)
    if not seconds and m_at:
        hour, minute = int(m_at.group(1)), int(m_at.group(2) or 0)
        if m_at.group(3) in ("tarde", "noite") and hour < 12:
            hour += 12
        if hour <= 23 and minute <= 59:
            now = datetime.now()
            target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target <= now or re.search(r"\bamanha\b", t):
                target += timedelta(days=1)
            at_ts = target.timestamp()
            seconds = at_ts - now.timestamp()
    if not seconds:
        if re.search(r"\bamanha\b", t):
            return f"Amanhã a que horas? Por exemplo: {get_name()}, me lembra amanhã às 9h de pagar a conta."
        return f"Para quando? Por exemplo: {get_name()}, me lembra de beber água em 20 minutos."

    # Texto do lembrete: o que vem depois de "de"/"para", sem a parte do tempo.
    what = t
    what = re.sub(r"\b(me lembr[ae]|lembra[- ]me|cria um lembrete|crie um lembrete|lembrete|me avis[ae]|avisa[- ]me|me chama)\b", " ", what)
    what = re.sub(r"\b(coloca|poe|cria|crie|liga|inicia|um|uma|o|a)?\s*\b(timer|temporizador|cronometro|alarme|despertador)\b", " ", what)
    what = re.sub(r"\b(em|daqui a|daqui|dentro de|por|de|para)?\s*\d+(?:[.,]\d+)?\s*(segundos?|minutos?|min|horas?)\b", " ", what)
    what = re.sub(r"\b(as|para as|pras|a)\s+\d{1,2}(\s*(h|horas?|:)\s*\d{0,2})?(\s*(da|de)\s+(manha|tarde|noite))?\b", " ", what)
    what = re.sub(r"\b(amanha|hoje)\b", " ", what)
    what = re.sub(r"^\s*(de|para|pra|que|sobre)\s+", "", re.sub(r"\s+", " ", what).strip())
    what = re.sub(r"\s+", " ", what).strip(" ,.")
    kind = "timer" if is_timer and not is_rem else ("alarme" if is_alarm and not is_rem else "lembrete")
    if kind == "timer":
        what = ""
    out = await c.run("set_reminder", {"text": what, "in_seconds": int(max(5, seconds)), "kind": kind})
    if not _ok(out):
        return _err(out)
    due = out["data"]["due"][:5]
    if kind == "timer":
        return f"Timer de {_human(seconds)} iniciado."
    if kind == "alarme":
        return f"Alarme marcado para as {due}."
    return f"Combinado. Às {due} eu te lembro" + (f" de {what}." if what else ".")


def _human(seconds: float) -> str:
    s = int(round(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    parts = []
    if h:
        parts.append(f"{h} hora" + ("s" if h > 1 else ""))
    if m:
        parts.append(f"{m} minuto" + ("s" if m > 1 else ""))
    if sec and not h:
        parts.append(f"{sec} segundo" + ("s" if sec > 1 else ""))
    return " e ".join(parts) or "alguns segundos"


@skill
async def search(c: Ctx) -> str | None:
    t = c.t
    m = re.search(r"^(?:pesquisa|pesquisar|pesquise|procura|procurar|procure|busca|buscar|busque|google|da um google)(?:\s+(?:no|na)\s+(google|youtube|internet|web))?\s+(?:sobre\s+|por\s+)?(?P<q>.+?)(?:\s+(?:no|na)\s+(?P<site>google|youtube|internet|web))?$", t)
    m2 = re.search(r"^(?:toca|tocar|coloca|poe|bota)\s+(?P<q>.+?)\s+no\s+youtube$", t)
    if m2:
        query, site = m2.group("q"), "youtube"
    elif m:
        query = m.group("q")
        site = "youtube" if "youtube" in (m.group(1) or "", m.group("site") or "") else "google"
    else:
        return None
    query = re.sub(r"\s+(pra mim|por favor)$", "", query).strip()
    if not query:
        return None
    out = await c.run("web_search", {"query": query, "site": site})
    if not _ok(out):
        return _err(out)
    return f"Pesquisando {query} no {'YouTube' if site == 'youtube' else 'Google'}."


@skill
async def window_ops(c: Ctx) -> str | None:
    t = c.t
    if re.search(r"^(minimiza|minimizar|minimize|esconde|esconder) (tudo|todas as janelas|as janelas)$|^(mostra|mostrar|ver) (a )?area de trabalho$", t):
        out = await c.run("show_desktop", {})
        return "Feito." if _ok(out) else _err(out)
    m = re.search(r"^(?:alterna|alternar|muda|mudar|vai|ir|troca|trocar)\s+(?:para|pra|pro)\s+(?:o\s+|a\s+)?(?P<app>.+)$", t)
    action = "focus"
    if not m:
        m = re.search(r"^(?P<verb>minimiza|minimizar|minimize|maximiza|maximizar|maximize|restaura|restaurar)\s+(?:o\s+|a\s+)?(?P<app>.+)$", t)
        if not m:
            return None
        verb = m.group("verb")
        action = "minimize" if verb.startswith("minimiz") else "maximize" if verb.startswith("maximiz") else "restore"
    app = m.group("app").strip()
    if app in ("tudo", "todas", "a janela", "janela"):
        return None
    out = await c.run("window_action", {"app": intents_spoken(app), "action": action})
    if not _ok(out):
        return _err(out)
    data = out.get("data") or {}
    if not data.get("done"):
        return f"Não encontrei nenhuma janela de {app} aberta."
    return {"focus": "Pronto.", "minimize": "Minimizado.", "maximize": "Maximizado.", "restore": "Restaurado."}[action]


@skill
async def folders(c: Ctx) -> str | None:
    m = re.search(r"^(?:abr[ea]|abrir|abra|mostra|mostrar|vai para|vai pra|entra na|entra em)\s+(?:a\s+|as\s+|os\s+)?(?:(?:minha|minhas|meu|meus)\s+)?(?:pasta\s+(?:de\s+|da\s+|do\s+)?)?(?P<f>downloads?|documentos|area de trabalho|desktop|imagens|fotos|musicas|videos)$", c.t)
    if not m:
        return None
    name = m.group("f")
    name = "downloads" if name.startswith("download") else name
    out = await c.run("open_user_folder", {"name": name})
    if not _ok(out):
        return _err(out)
    if not (out.get("data") or {}).get("opened"):
        return "Não encontrei essa pasta neste computador."
    labels = {"area de trabalho": "a área de trabalho", "desktop": "a área de trabalho", "musicas": "a pasta Músicas", "videos": "a pasta Vídeos"}
    return f"Abrindo {labels.get(name, 'a pasta ' + name.capitalize())}."


def intents_spoken(app: str) -> str:
    from app.computer.apps import spoken_fix

    fixed = spoken_fix(app)
    return {"vscode": "Visual Studio Code"}.get(fixed, fixed)


@skill
async def system_info(c: Ctx) -> str | None:
    t = c.t
    if re.search(r"\b(como (esta|ta|anda)|status|estado|situacao)\b.*\b(computador|pc|sistema|maquina)\b|\b(uso|consumo) (de|da) (cpu|memoria|ram|processador)\b|^(cpu|memoria|ram)$|\bverifica(r)? o (computador|pc|sistema)\b|\b(algum|tem) problema no (computador|pc)\b", t):
        out = await c.run("get_system_status", {})
        if not _ok(out):
            return _err(out)
        d = out["data"]
        cpu, ram, disk = round(d["cpu"]["percent"]), round(d["memory"]["percent"]), round(d["disk"]["percent"])
        alerts = []
        if cpu >= 85:
            alerts.append("o processador está bem carregado")
        if ram >= 90:
            alerts.append("a memória está quase cheia")
        if disk >= 90:
            alerts.append("o disco está quase cheio")
        base = f"O processador está em {cpu} por cento, a memória em {ram} por cento e o disco principal em {disk} por cento."
        return base + (" Atenção: " + " e ".join(alerts) + "." if alerts else " Tudo dentro do normal.")
    if re.search(r"\b(espaco|armazenamento)\b.*\b(disco|hd|ssd|livre|sobrando)\b|\bquanto (de )?espaco\b", t):
        out = await c.run("get_disks", {})
        if not _ok(out) or not out["data"]:
            return _err(out) if not _ok(out) else "Não consegui ler os discos."
        parts = [f"{d['mount'].rstrip(chr(92))} com {round(d['free_gb'])} gigabytes livres" for d in out["data"][:3]]
        return "Você tem " + "; ".join(parts) + "."
    if re.search(r"\b(internet|conexao|rede|wifi|wi fi)\b.*\b(funcionando|ok|caiu|esta|ta|como|tem)\b|\btem internet\b|\bestou (sem|com) internet\b", t):
        out = await c.run("check_connectivity", {})
        if not _ok(out):
            return _err(out)
        d = out["data"]
        return (f"Internet funcionando, com latência de {round(d['latency_ms'])} milissegundos." if d["internet"]
                else "Parece que você está sem internet no momento.")
    if re.search(r"\b(o que|quem|qual programa|quais programas|que programa)\b.*\b(pesando|consumindo|gastando|usando mais|travando)\b|\bprocessos? (mais )?pesados?\b", t):
        mem = re.search(r"\b(memoria|ram)\b", t)
        out = await c.run("list_top_processes", {"limit": 3, "sort_by": "memory" if mem else "cpu"})
        if not _ok(out) or not out["data"]:
            return _err(out) if not _ok(out) else "Nada fora do normal."
        if mem:
            items = [f"{p['name'].removesuffix('.exe')} com {round(p['memory_mb'])} megabytes" for p in out["data"]]
        else:
            items = [f"{p['name'].removesuffix('.exe')} com {p['cpu_percent']} por cento" for p in out["data"]]
        return "Os que mais pesam agora são: " + ", ".join(items) + "."
    return None


@skill
async def time_date(c: Ctx) -> str | None:
    t = c.t
    now = datetime.now()
    if re.search(r"\b(que horas|qual a hora|que hora|horas sao|me diz a hora|hora certa)\b|^horas?$", t):
        h, m = now.hour, now.minute
        return f"São {h} hora{'s' if h != 1 else ''}" + (f" e {m} minuto{'s' if m != 1 else ''}." if m else " em ponto.")
    if re.search(r"\b(que dia|qual (a )?data|dia (e|eh) hoje|data de hoje|que dia da semana)\b", t):
        return f"Hoje é {DIAS[now.weekday()]}, {now.day} de {MESES[now.month - 1]} de {now.year}."
    return None


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod}


def safe_eval(expr: str) -> float:
    """Calcula só aritmética (números, + - * / ** %). Nada de código."""
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("expoente grande demais")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError("expressão não permitida")
    return ev(ast.parse(expr, mode="eval"))


def _fmt(n: float) -> str:
    if abs(n - round(n)) < 1e-9:
        return f"{int(round(n)):,}".replace(",", ".")
    return f"{n:,.4f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


@skill
async def calculator(c: Ctx) -> str | None:
    t = words_to_numbers(c.t)
    m = re.search(r"^(?:quanto (?:e|eh|da|fica)|calcula|calcule|qual (?:e|eh) o resultado de|resolve)\s+(?P<e>.+?)\??$", t)
    if not m:
        return None
    e = m.group("e")
    pct = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:%|por cento)\s+(?:de|do|da)\s+(\d+(?:[.,]\d+)?)", e)
    if pct:
        a, b = (float(x.replace(",", ".")) for x in pct.groups())
        return f"{_fmt(a)} por cento de {_fmt(b)} é {_fmt(a * b / 100)}."
    root = re.fullmatch(r"(?:a\s+)?raiz(?: quadrada)? de (\d+(?:[.,]\d+)?)", e)
    if root:
        v = float(root.group(1).replace(",", "."))
        return f"A raiz quadrada de {_fmt(v)} é {_fmt(v ** 0.5)}."
    expr = e
    for words, sym in ((r"\bdividido por\b|\bdividido\b|÷", "/"), (r"\bvezes\b|\bx\b|×", "*"), (r"\bmais\b", "+"),
                       (r"\bmenos\b", "-"), (r"\belevado a\b|\belevado ao\b", "**"), (r"\bao quadrado\b", "**2"), (r"\bao cubo\b", "**3")):
        expr = re.sub(words, f" {sym} ", expr)
    expr = re.sub(r"(\d),(\d)", r"\1.\2", expr)
    if not re.fullmatch(r"[\d.\s+\-*/()%]+", expr) or not re.search(r"\d", expr):
        return None
    try:
        value = safe_eval(expr)
    except ZeroDivisionError:
        return "Não dá para dividir por zero."
    except Exception:
        return None
    return f"Dá {_fmt(value)}."


_GREET = re.compile(r"^(bom dia|boa tarde|boa noite|oi|ola|e ai|eai|salve|fala|opa|hey|hello)( tudo bem| tudo bom| beleza)?$")


@skill
async def small_talk(c: Ctx) -> str | None:
    t = c.t
    raw = _norm(c.text)
    if not t and is_only_wake(raw):
        return random.choice(["À sua disposição.", "Pois não?", "Estou aqui."])
    raw_wo_name = re.sub(rf"\s+({wake_regex()})$", "", raw).strip()
    raw_wo_name = re.sub(rf"\s+({wake_regex()})\s+", " ", raw_wo_name)
    if _GREET.match(t) or _GREET.match(raw_wo_name):
        h = datetime.now().hour
        period = "Bom dia" if 5 <= h < 12 else "Boa tarde" if 12 <= h < 18 else "Boa noite"
        if re.search(r"\b(tudo bem|tudo bom|beleza)\b", raw):
            return f"{period}. Tudo em ordem por aqui, todos os sistemas operacionais. E com você?"
        return f"{period}. Estou operacional e aguardando suas instruções."
    t_wo_name = re.sub(rf"\s+({wake_regex()})(?=\s|$)", "", t).strip()
    if re.fullmatch(r"(muito )?(obrigad[oa]|valeu|vlw|brigad[oa]|agradeco|obrigadao)( mesmo)?", t_wo_name):
        return random.choice(["Sempre à disposição.", "Disponha.", "Às ordens."])
    if re.fullmatch(r"(tudo bem|como (voce )?(esta|vai)|tudo certo|como vai voce)( com voce)?", t):
        return "Tudo em ordem, obrigado por perguntar. Todos os sistemas operacionais. Em que posso ajudar?"
    if re.fullmatch(r"(quem (e|eh) voce|qual (e )?(o )?seu nome|como (voce )?se chama|o que (e|eh) voce|se apresenta|apresente se)", t):
        return (f"Eu sou o {get_name()}, seu assistente pessoal. Rodo inteiramente no seu computador: "
                "converso, abro programas, controlo música e volume, crio lembretes e cuido do sistema.")
    if re.fullmatch(r"(tchau|ate mais|ate logo|pode descansar|ate amanha|falou)", t_wo_name):
        return "Até mais. Estarei por aqui se precisar."
    if re.search(r"\b(o que (voce )?(sabe|consegue|pode) fazer|quais (sao )?(os )?(seus )?comandos|me ajuda|ajuda|lista de comandos|o que eu posso (te )?(pedir|falar|dizer))\b", t):
        return ("Posso abrir e fechar programas, controlar música e volume, criar lembretes e timers, "
                "pesquisar no Google e no YouTube, abrir pastas, ver como está o computador, dizer a hora, fazer contas "
                "e conversar. Aperte A e abra a aba Comandos para ver todas as frases.")
    return None


@skill
async def apps(c: Ctx) -> str | None:
    intent = intents.parse(c.text)
    if intent is None:
        return None
    return await intents.execute(intent, c.run)


async def handle(text: str, run_tool: RunTool) -> str | None:
    """Tenta cada habilidade em ordem. None = deixe a IA responder."""
    # Símbolos que a normalização removeria viram palavras (para contas e porcentagens).
    prepared = text.replace("%", " por cento ")
    prepared = re.sub(r"(?<=\d)\s*\+\s*(?=\d)", " mais ", prepared)
    prepared = re.sub(r"(?<=\d)\s*[*×]\s*(?=\d)", " vezes ", prepared)
    prepared = re.sub(r"(?<=\d)\s*[/÷]\s*(?=\d)", " dividido por ", prepared)
    prepared = re.sub(r"(?<=\d)\s*-\s*(?=\d)", " menos ", prepared)
    prepared = re.sub(r"(?<=\d)\s*\^\s*(?=\d)", " elevado a ", prepared)
    t = _strip_wake(_norm(prepared))

    async def run(name: str, args: dict[str, Any]) -> dict[str, Any]:
        out = await run_tool(name, args)
        if not out.get("ok") and str(out.get("error", "")).startswith("Ferramenta desconhecida"):
            raise _Unavailable(name)
        return out

    ctx = Ctx(text=text, t=t, run=run)
    for fn in SKILLS:
        try:
            reply = await fn(ctx)
        except _Unavailable:
            continue   # ferramenta desativada/ausente: deixa a próxima habilidade ou a IA tentar
        if reply:
            return reply
    return None


class _Unavailable(Exception):
    pass


# ------------------------------------------------------------ catálogo
CATALOG: list[dict[str, Any]] = [
    {"category": "Aplicativos", "icon": "app", "examples": [
        "Jarvis, abrir Spotify", "Jarvis, abre o Chrome e o Discord", "Jarvis, fecha o Spotify",
        "Jarvis, fecha o Chrome que travou", "Jarvis, alterna para o VS Code", "Jarvis, minimiza o Chrome", "Jarvis, maximiza o Spotify"]},
    {"category": "Música e volume", "icon": "music", "examples": [
        "Jarvis, pausa", "Jarvis, toca", "Jarvis, próxima música", "Jarvis, música anterior",
        "Jarvis, aumenta o volume", "Jarvis, abaixa muito o volume", "Jarvis, volume em 40", "Jarvis, mudo"]},
    {"category": "Lembretes e timers", "icon": "timer", "examples": [
        "Jarvis, me lembra de beber água em 20 minutos", "Jarvis, timer de 5 minutos", "Jarvis, me lembra às 15h de ligar pro João",
        "Jarvis, alarme às 7 da manhã", "Jarvis, quais são meus lembretes?", "Jarvis, cancela o lembrete", "Jarvis, cancela todos os lembretes"]},
    {"category": "Internet", "icon": "globe", "examples": [
        "Jarvis, pesquisa receita de bolo de cenoura", "Jarvis, pesquisa no YouTube aula de Python", "Jarvis, toca lo-fi no YouTube",
        "Jarvis, abre o YouTube", "Jarvis, abre o Gmail", "Jarvis, tem internet?"]},
    {"category": "Pastas e janelas", "icon": "folder", "examples": [
        "Jarvis, abre a pasta Downloads", "Jarvis, abre meus documentos", "Jarvis, mostra a área de trabalho", "Jarvis, minimiza tudo"]},
    {"category": "Computador", "icon": "cpu", "examples": [
        "Jarvis, como está meu computador?", "Jarvis, quanto espaço tenho no disco?", "Jarvis, o que está pesando no PC?",
        "Jarvis, o que está consumindo mais memória?", "Jarvis, bloqueia a tela", "Jarvis, desliga o computador", "Jarvis, reinicia o PC",
        "Jarvis, cancela o desligamento"]},
    {"category": "Hora e contas", "icon": "clock", "examples": [
        "Jarvis, que horas são?", "Jarvis, que dia é hoje?", "Jarvis, quanto é 15 vezes 32?", "Jarvis, quanto é 20% de 150?",
        "Jarvis, quanto é a raiz de 144?"]},
    {"category": "Conversa", "icon": "chat", "examples": [
        "Bom dia, Jarvis", "Jarvis, tudo bem?", "Jarvis, quem é você?", "Jarvis, o que você sabe fazer?", "Obrigado, Jarvis",
        "Jarvis, me conta uma curiosidade", "Jarvis, me explica o que é inteligência artificial"]},
    {"category": "Painel", "icon": "panel", "examples": [
        "Jarvis, aparecer painel", "Jarvis, esconder painel", "Jarvis, para (interrompe a fala)"]},
]
