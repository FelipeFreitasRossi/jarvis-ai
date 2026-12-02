"""Perfis dos agentes especializados.

Cada ferramenta declara a qual agente pertence (`ToolSpec.agent`). Nesta fase o
JARVIS CORE coordena tudo e enxerga as ferramentas de todos os agentes ativos;
a delegação com sub-planejadores dedicados entra na Etapa 10. A separação já
existe para que permissões e ferramentas fiquem bem delimitadas.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentProfile:
    id: str
    name: str
    role: str
    stage: int          # etapa do roadmap em que o agente fica operacional
    enabled: bool = True


AGENTS: dict[str, AgentProfile] = {
    a.id: a
    for a in [
        AgentProfile("core", "Núcleo", "Interpreta solicitações e coordena os demais agentes.", 2),
        AgentProfile("system", "Sistema", "Windows, processos, arquivos e configurações.", 5),
        AgentProfile("web", "Web", "Navegação, pesquisa e automação de sites.", 7),
        AgentProfile("vision", "Visão", "Interpretação de imagens e da tela.", 9),
        AgentProfile("developer", "Desenvolvedor", "Programação, análise de código e projetos.", 10),
        AgentProfile("memory", "Memória", "Memória e recuperação contextual.", 6),
    ]
}


def active_agent_ids() -> set[str]:
    return {a.id for a in AGENTS.values() if a.enabled}
