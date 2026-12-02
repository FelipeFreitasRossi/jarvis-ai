import os
import tempfile
from pathlib import Path

import pytest

from app.security.paths import PathGuard, PathNotAllowedError


def _guard():
    base = Path(tempfile.mkdtemp(prefix="jarvis-guard-")).resolve()
    (base / "projetos").mkdir()
    return base, PathGuard([str(base)])


def test_allows_path_inside_allowed_dir():
    base, guard = _guard()
    assert guard.resolve(base / "projetos" / "a.txt") == (base / "projetos" / "a.txt").resolve()


def test_allows_allowed_dir_itself():
    base, guard = _guard()
    assert guard.resolve(base) == base


def test_blocks_parent_traversal():
    base, guard = _guard()
    with pytest.raises(PathNotAllowedError):
        guard.resolve(str(base / "projetos" / ".." / ".." / "fora.txt"))


def test_blocks_relative_paths():
    _, guard = _guard()
    with pytest.raises(PathNotAllowedError):
        guard.resolve("projetos/a.txt")


def test_blocks_sibling_with_common_prefix():
    base, guard = _guard()
    sibling = Path(str(base) + "-malicioso") / "x.txt"
    with pytest.raises(PathNotAllowedError):
        guard.resolve(sibling)


def test_blocks_empty_and_null_byte():
    base, guard = _guard()
    for bad in ["", "   ", str(base) + "\x00evil"]:
        with pytest.raises(PathNotAllowedError):
            guard.resolve(bad)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlink indisponível")
def test_blocks_symlink_escaping_allowed_area():
    base, guard = _guard()
    outside = Path(tempfile.mkdtemp(prefix="jarvis-outside-"))
    link = base / "atalho"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except OSError:
        pytest.skip("sem permissão para criar symlink")
    with pytest.raises(PathNotAllowedError):
        guard.resolve(link / "segredo.txt")


def test_blocks_sensitive_fragments_even_if_parent_allowed():
    base, guard = _guard()
    with pytest.raises(PathNotAllowedError):
        guard.resolve(base / ".ssh" / "id_rsa")
