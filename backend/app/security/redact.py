"""Remoção de segredos de textos e estruturas antes de logar ou persistir."""
from __future__ import annotations

import logging
import re
from typing import Any

REDACTED = "***REDACTED***"

_SECRET_KEYS = re.compile(r"(api[_-]?key|token|secret|password|senha|passwd|authorization|credential)", re.I)

_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),               # OpenAI e similares
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}"),     # cabeçalhos Bearer
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),                  # GitHub PAT
    re.compile(r"AKIA[0-9A-Z]{16}"),                      # AWS access key
    re.compile(r"(?i)(senha|password|token|api[_ -]?key)\s*[:=]\s*\S+"),
]


def redact_text(text: str) -> str:
    if not text:
        return text
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(REDACTED, text)
    return text


def redact(value: Any) -> Any:
    """Redige recursivamente dicts/listas/strings."""
    if isinstance(value, dict):
        return {
            k: (REDACTED if isinstance(k, str) and _SECRET_KEYS.search(k) else redact(v))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return type(value)(redact(v) for v in value)
    if isinstance(value, str):
        return redact_text(value)
    return value


def contains_secret(text: str) -> bool:
    return any(p.search(text or "") for p in _SECRET_PATTERNS)


class RedactingFilter(logging.Filter):
    """(Legado) Prefira app.core.logging_setup.RedactingFormatter, que não altera os registros."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        try:
            msg = record.getMessage()
        except Exception:  # pragma: no cover
            return True
        record.msg = redact_text(msg)
        record.args = ()
        return True
