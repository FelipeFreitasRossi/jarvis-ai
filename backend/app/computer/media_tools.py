"""Ferramentas de mídia, volume, área de trabalho, energia, pesquisa e pastas do usuário."""
from __future__ import annotations

from typing import Literal
from urllib.parse import quote_plus

from pydantic import BaseModel, Field

from app.ai.tools import registry
from app.computer import media, windows
from app.security.permissions import PermissionLevel


class MediaArgs(BaseModel):
    action: Literal["play_pause", "next", "previous", "stop", "mute", "volume_up", "volume_down"]
    steps: int = Field(5, ge=1, le=50, description="Para volume: cada passo = 2%")


@registry.tool(
    name="media_control",
    description="Controla a mídia do Windows: tocar/pausar, próxima, anterior, parar, mudo, aumentar ou diminuir o volume.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=MediaArgs,
)
def media_control(args: MediaArgs):
    return media.media(args.action, args.steps)


class VolumeArgs(BaseModel):
    level: int = Field(ge=0, le=100, description="Volume desejado em %")


@registry.tool(
    name="set_volume",
    description="Ajusta o volume do Windows para uma porcentagem exata.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=VolumeArgs,
)
def set_volume(args: VolumeArgs):
    return media.set_volume(args.level)


@registry.tool(
    name="show_desktop",
    description="Minimiza todas as janelas e mostra a área de trabalho (ou restaura, se chamado de novo).",
    level=PermissionLevel.CONTROLLED,
    agent="system",
)
def show_desktop(_args):
    return media.show_desktop()


@registry.tool(
    name="lock_screen",
    description="Bloqueia a tela do Windows.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
)
def lock_screen(_args):
    return media.lock_screen()


class PowerArgs(BaseModel):
    action: Literal["shutdown", "restart"]
    delay_seconds: int = Field(30, ge=10, le=600)


@registry.tool(
    name="power_action",
    description="Desliga ou reinicia o computador após alguns segundos (pode ser cancelado). Exige confirmação.",
    level=PermissionLevel.SENSITIVE,
    agent="system",
    args=PowerArgs,
    summarize=lambda a: f"{'Desligar' if a.action == 'shutdown' else 'Reiniciar'} o computador em {a.delay_seconds} segundos",
)
def power_action(args: PowerArgs):
    return media.power(args.action, args.delay_seconds)


@registry.tool(
    name="cancel_power_action",
    description="Cancela um desligamento ou reinício agendado.",
    level=PermissionLevel.SAFE,
    agent="system",
)
def cancel_power_action(_args):
    return media.power("cancel")


class SearchArgs(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    site: Literal["google", "youtube"] = "google"


@registry.tool(
    name="web_search",
    description="Abre uma pesquisa no navegador (Google ou YouTube).",
    level=PermissionLevel.CONTROLLED,
    agent="web",
    args=SearchArgs,
)
def web_search(args: SearchArgs):
    url = (f"https://www.youtube.com/results?search_query={quote_plus(args.query)}" if args.site == "youtube"
           else f"https://www.google.com/search?q={quote_plus(args.query)}")
    return windows.open_url(url)


class KnownFolderArgs(BaseModel):
    name: Literal["downloads", "documentos", "area de trabalho", "desktop", "imagens", "fotos", "musicas", "videos"]


@registry.tool(
    name="open_user_folder",
    description="Abre uma pasta padrão do usuário no Explorador: downloads, documentos, área de trabalho, imagens, músicas ou vídeos.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=KnownFolderArgs,
)
def open_user_folder(args: KnownFolderArgs):
    path = media.known_folder(args.name)
    if path is None:
        return {"opened": None, "reason": "Pasta não encontrada neste computador."}
    return windows.open_folder(path)
