"""Ferramentas do agente SYSTEM para aplicativos, janelas, pastas e sites."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.ai.tools import registry
from app.computer import windows
from app.computer.apps import AppIndex
from app.core.config import get_settings
from app.security.permissions import PermissionLevel

_index: AppIndex | None = None


def app_index() -> AppIndex:
    global _index
    if _index is None:
        _index = AppIndex(blocked=get_settings().blocked_apps)
    return _index


class FindAppArgs(BaseModel):
    query: str = Field("", max_length=100, description="Parte do nome do aplicativo; vazio lista os primeiros")


@registry.tool(
    name="search_installed_apps",
    description="Pesquisa aplicativos instalados (Menu Iniciar) pelo nome.",
    agent="system",
    args=FindAppArgs,
)
def search_installed_apps(args: FindAppArgs):
    return [e.public() for e in app_index().search(args.query, limit=25)]


class OpenAppArgs(BaseModel):
    name: str = Field(min_length=1, max_length=100, description="Nome do aplicativo, ex.: 'Google Chrome', 'VS Code', 'calculadora'")


@registry.tool(
    name="open_app",
    description="Abre um aplicativo instalado pelo nome e verifica se o processo iniciou. Não executa comandos de terminal.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=OpenAppArgs,
    timeout=20,
)
def open_app(args: OpenAppArgs):
    entry, alternatives = app_index().find(args.name)
    if entry is None:
        if alternatives:
            return {"opened": None, "ambiguous": True, "candidates": [a.name for a in alternatives],
                    "hint": "Pergunte ao usuário qual destes ele quer abrir."}
        return {"opened": None, "found": False, "hint": "Nenhum aplicativo instalado com esse nome."}
    return windows.launch(entry)


class OpenAppByIdArgs(BaseModel):
    id: str = Field(min_length=1, max_length=200)


@registry.tool(
    name="open_app_by_id",
    description="Abre um aplicativo pelo identificador exato retornado por search_installed_apps.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=OpenAppByIdArgs,
    timeout=20,
)
def open_app_by_id(args: OpenAppByIdArgs):
    entry = app_index().get(args.id)
    if entry is None:
        return {"opened": None, "found": False}
    return windows.launch(entry)


@registry.tool(
    name="list_open_windows",
    description="Lista as janelas de aplicativos abertas no momento, com processo e uso de memória.",
    agent="system",
)
def list_open_windows(_args):
    return windows.list_windows()


class WindowArgs(BaseModel):
    app: str = Field(min_length=1, max_length=100, description="Nome do aplicativo ou parte do título da janela")
    action: Literal["focus", "minimize", "maximize", "restore"] = Field(description="focus = alternar para a janela")


@registry.tool(
    name="window_action",
    description="Alterna para, minimiza, maximiza ou restaura a janela de um aplicativo aberto.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=WindowArgs,
)
def window_action(args: WindowArgs):
    return windows.window_action(args.app, args.action)


class CloseArgs(BaseModel):
    app: str = Field(min_length=2, max_length=100, description="Nome do aplicativo ou parte do título da janela")


@registry.tool(
    name="close_app",
    description="Fecha as janelas de um aplicativo de forma normal (ele pode pedir para salvar). Use primeiro esta opção.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=CloseArgs,
)
def close_app(args: CloseArgs):
    return windows.close_app(args.app)


@registry.tool(
    name="force_close_app",
    description="Encerra à força um aplicativo travado. Dados não salvos são perdidos. Exige confirmação do usuário.",
    level=PermissionLevel.SENSITIVE,
    agent="system",
    args=CloseArgs,
    summarize=lambda a: f"Encerrar à força o aplicativo '{a.app}' (dados não salvos serão perdidos)",
)
def force_close_app(args: CloseArgs):
    return windows.force_close(args.app)


class FolderArgs(BaseModel):
    path: str = Field(min_length=3, max_length=400, description="Caminho absoluto da pasta, dentro dos diretórios permitidos")


@registry.tool(
    name="open_folder",
    description="Abre uma pasta no Explorador de Arquivos (somente dentro dos diretórios permitidos).",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=FolderArgs,
)
def open_folder(args: FolderArgs):
    from app.core.container import get_container

    return windows.open_folder(get_container().paths.resolve(args.path))


@registry.tool(
    name="list_allowed_folders",
    description="Lista os diretórios que o assistente tem permissão de acessar (ex.: Desktop, Documentos).",
    agent="system",
)
def list_allowed_folders(_args):
    from app.core.container import get_container

    return [str(p) for p in get_container().paths.allowed_dirs]


class UrlArgs(BaseModel):
    url: str = Field(min_length=8, max_length=2000, description="Endereço completo começando com https://")


@registry.tool(
    name="open_website",
    description="Abre um site no navegador padrão (ex.: https://www.youtube.com).",
    level=PermissionLevel.CONTROLLED,
    agent="web",
    args=UrlArgs,
)
def open_website(args: UrlArgs):
    return windows.open_url(args.url)
