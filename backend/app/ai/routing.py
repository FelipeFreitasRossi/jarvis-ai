"""Classifica pedidos para decidir quanto contexto mandar à IA."""
from __future__ import annotations

import re

from app.core.assistant import strip_wake

_INFO = re.compile(
    r"^(o que (e|eh|sao|significa|foi|era)|quem (e|eh|foi|sao|inventou|descobriu|criou)|qual (e|eh|foi|a diferenca|o significado|o sentido)|"
    r"quais (sao|foram)|por ?que|porque|como (funciona|surgiu|fazer|faco|se faz|e feito|posso|eu |surgiu|nasceu)|quando (foi|surgiu|aconteceu)|"
    r"onde (fica|e|eh)|me (explica|explique|conta|conte|fala|fale|diz|diga|ensina|ensine|da|de|recomenda|sugere|ajuda a entender)|"
    r"explica|explique|defina|define|traduz|traduza|resume|resuma|escreve|escreva|cria|crie|inventa|conta|fala sobre|"
    r"voce (acha|sabe|gosta|conhece|pode me explicar)|vale a pena|qual seria|o que voce|da (uma|um) (dica|ideia|sugestao))"
)
_ACTION = re.compile(
    r"\b(abr[aei]|abrir|fech|toca|tocar|pausa|volume|lembr|timer|alarme|pesquis|procur|deslig|reinici|bloque|minimiz|maximiz|"
    r"pasta|aplicativo|programa aberto|processo|meu (computador|pc|notebook)|no (computador|pc)|memoria ram|uso de cpu|disco|"
    r"minha internet|tem internet|internet (caiu|esta|ta)|janela|arquivo|minha tela)"
)


def is_conversational(text: str) -> bool:
    """Pergunta de conhecimento/conversa (sem ação no computador): dispensa as ferramentas."""
    from app.ai.intents import _norm

    t = strip_wake(_norm(text))
    return bool(_INFO.match(t)) and not _ACTION.search(t)
