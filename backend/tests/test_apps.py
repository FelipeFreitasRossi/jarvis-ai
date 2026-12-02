import tempfile
from pathlib import Path

from app.computer.apps import AppIndex, is_blocked, normalize


def _index():
    root = Path(tempfile.mkdtemp(prefix="startmenu-"))
    (root / "Sub").mkdir()
    for name in ["Google Chrome.lnk", "Visual Studio Code.lnk", "Spotify.lnk", "Sub/Discord.lnk",
                 "Windows PowerShell.lnk", "Uninstall Spotify.lnk", "Prompt de Comando.lnk", "readme.txt",
                 "Microsoft Edge.lnk", "Steam.url"]:
        (root / name).write_text("x")
    return AppIndex(roots=[root], blocked=["Steam"])


def test_normalize_removes_accents_and_symbols():
    assert normalize("Configurações  do Windows!") == "configuracoes do windows"


def test_shells_uninstallers_and_user_blocklist_are_excluded():
    names = {e.name for e in _index().entries()}
    assert {"Google Chrome", "Visual Studio Code", "Spotify", "Discord", "Microsoft Edge"} <= names
    assert not names & {"Windows PowerShell", "Uninstall Spotify", "Prompt de Comando", "Steam", "readme"}
    assert is_blocked("cmd") and is_blocked("Windows Terminal") and not is_blocked("Spotify")


def test_builtins_present():
    names = {e.name for e in _index().entries()}
    assert "Calculadora" in names and "Bloco de Notas" in names


def test_alias_and_fuzzy_matching():
    idx = _index()
    assert idx.find("chrome")[0].name == "Google Chrome"
    assert idx.find("vs code")[0].name == "Visual Studio Code"
    assert idx.find("vscode")[0].name == "Visual Studio Code"
    assert idx.find("Spotfy")[0].name == "Spotify"          # erro de digitação/fala
    assert idx.find("calculadora")[0].name == "Calculadora"
    assert idx.find("discord")[0].name == "Discord"


def test_unknown_app_returns_none():
    entry, alts = _index().find("photoshop")
    assert entry is None


def test_blocked_app_cannot_be_found():
    entry, _ = _index().find("powershell")
    assert entry is None or "powershell" not in normalize(entry.name)


def test_store_apps_are_indexed_and_blocked_ones_skipped():
    idx = AppIndex(roots=[], store_loader=lambda: [
        ("Spotify", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"),
        ("WhatsApp", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"),
        ("Windows PowerShell", "{1AC14E77}\\WindowsPowerShell\\v1.0\\powershell.exe"),
    ])
    names = {e.name: e for e in idx.entries()}
    assert names["Spotify"].source == "store"
    assert names["Spotify"].target == "shell:AppsFolder\\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"
    assert "Windows PowerShell" not in names


def test_spoken_spellings_are_understood():
    idx = AppIndex(roots=[], store_loader=lambda: [("Spotify", "a!b"), ("WhatsApp", "c!d"), ("Google Chrome", "e!f")])
    assert idx.find("espotifai")[0].name == "Spotify"
    assert idx.find("zap")[0].name == "WhatsApp"
    assert idx.find("crome")[0].name == "Google Chrome"
