"""Logging com redação automática de segredos e arquivo rotativo.

A redação é feita no Formatter (texto final), sem alterar os registros de log,
que são compartilhados entre vários handlers (inclusive os do Uvicorn).
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from app.core.config import DATA_DIR
from app.security.redact import redact_text

LOG_DIR = DATA_DIR / "logs"
_configured = False


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))


def setup_logging(level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fmt = RedactingFormatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")

    root = logging.getLogger()
    root.setLevel(level)
    for h in list(root.handlers):
        root.removeHandler(h)

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)

    try:
        # delay=True: só abre o arquivo ao escrever (evita conflito se outro processo estiver com ele aberto)
        file_handler = RotatingFileHandler(LOG_DIR / "jarvis.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8", delay=True)
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    except OSError:
        pass

    # O Uvicorn passa a usar os mesmos handlers (sem configuração própria, ver main.py).
    for name in ("uvicorn", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers.clear()
        lg.propagate = True
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)   # sem uma linha por requisição
    for noisy in ("httpx", "httpcore", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    _configured = True
