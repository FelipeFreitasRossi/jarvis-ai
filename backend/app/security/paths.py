"""Validação de caminhos contra a lista de diretórios permitidos.

Toda ferramenta que toca o sistema de arquivos DEVE passar o caminho por
`PathGuard.resolve()` antes de usá-lo. Isso bloqueia path traversal (`..`),
links simbólicos que escapam da área permitida e caminhos de sistema.
"""
from __future__ import annotations

import os
from pathlib import Path


class PathNotAllowedError(PermissionError):
    pass


# Nunca permitidos, mesmo que o usuário inclua um diretório pai por engano.
_BLOCKED_FRAGMENTS = (
    "windows\\system32",
    "windows/system32",
    "program files",
    "programdata",
    "appdata\\roaming\\microsoft\\credentials",
    ".ssh",
    ".aws",
    ".gnupg",
)


def _norm(p: Path) -> str:
    return os.path.normcase(str(p))


class PathGuard:
    def __init__(self, allowed_dirs: list[str] | list[Path]):
        self._allowed: list[Path] = []
        for d in allowed_dirs:
            try:
                self._allowed.append(Path(d).expanduser().resolve(strict=False))
            except OSError:
                continue

    @property
    def allowed_dirs(self) -> list[Path]:
        return list(self._allowed)

    def is_allowed(self, path: str | Path) -> bool:
        try:
            self.resolve(path)
            return True
        except PathNotAllowedError:
            return False

    def resolve(self, path: str | Path) -> Path:
        """Resolve o caminho (seguindo symlinks) e garante que está dentro de
        algum diretório permitido. Lança PathNotAllowedError caso contrário."""
        if path is None or str(path).strip() == "":
            raise PathNotAllowedError("Caminho vazio.")
        raw = str(path)
        if "\x00" in raw:
            raise PathNotAllowedError("Caminho inválido.")

        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            raise PathNotAllowedError("Use caminhos absolutos dentro dos diretórios permitidos.")

        resolved = candidate.resolve(strict=False)
        lowered = _norm(resolved).lower()
        if any(fragment in lowered for fragment in _BLOCKED_FRAGMENTS):
            raise PathNotAllowedError(f"Acesso a área protegida do sistema bloqueado: {resolved}")

        for base in self._allowed:
            if resolved == base or _is_relative_to(resolved, base):
                return resolved
        raise PathNotAllowedError(
            f"O caminho '{resolved}' está fora dos diretórios permitidos. "
            "Adicione-o em JARVIS_ALLOWED_DIRS se desejar autorizá-lo."
        )


def _is_relative_to(child: Path, parent: Path) -> bool:
    try:
        child_n = Path(_norm(child))
        parent_n = Path(_norm(parent))
        child_n.relative_to(parent_n)
        return True
    except ValueError:
        return False
