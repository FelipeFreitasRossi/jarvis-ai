"""Ferramentas de monitoramento expostas à IA (nível SEGURO, agente SYSTEM)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.tools import registry
from app.monitoring.system import monitor
from app.security.permissions import PermissionLevel

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


@registry.tool(
    name="get_system_status",
    description="Retorna uso atual de CPU, memória RAM, disco principal, rede e tempo ligado do computador.",
    level=PermissionLevel.SAFE,
    agent="system",
)
def get_system_status(_args):
    return monitor.snapshot()


class TopProcessesArgs(BaseModel):
    limit: int = Field(8, ge=1, le=30, description="Quantidade de processos")
    sort_by: Literal["cpu", "memory"] = Field("cpu", description="Ordenar por CPU ou memória")


@registry.tool(
    name="list_top_processes",
    description="Lista os processos que mais consomem CPU ou memória. Use para identificar programas pesados ou travados.",
    level=PermissionLevel.SAFE,
    agent="system",
    args=TopProcessesArgs,
)
def list_top_processes(args: TopProcessesArgs):
    return monitor.top_processes(limit=args.limit, sort_by=args.sort_by)


@registry.tool(
    name="get_disks",
    description="Lista todas as unidades de armazenamento com espaço usado e livre.",
    agent="system",
)
def get_disks(_args):
    return monitor.all_disks()


@registry.tool(
    name="get_temperatures",
    description="Consulta temperaturas do hardware, quando os sensores estiverem disponíveis.",
    agent="system",
)
def get_temperatures(_args):
    return monitor.temperatures()


@registry.tool(
    name="check_connectivity",
    description="Verifica se há conexão com a internet, latência e interfaces de rede ativas.",
    agent="system",
    timeout=5,
)
def check_connectivity(_args):
    return monitor.connectivity()


@registry.tool(
    name="get_os_info",
    description="Retorna informações do sistema operacional (versão do Windows, arquitetura, nome da máquina).",
    agent="system",
)
def get_os_info(_args):
    return monitor.os_info()


@registry.tool(
    name="get_current_datetime",
    description="Retorna a data e hora locais atuais.",
    agent="core",
)
def get_current_datetime(_args):
    now = datetime.now().astimezone()
    return {"iso": now.isoformat(), "weekday": DIAS[now.weekday()], "timezone": str(now.tzinfo)}
