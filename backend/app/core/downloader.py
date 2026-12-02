"""Download robusto de arquivos grandes (modelo de IA, vozes).

- Continua de onde parou (HTTP Range) se a conexão cair no meio.
- Tenta de novo automaticamente, com espera crescente.
- Usa os certificados do próprio Windows (truststore), o que funciona mesmo
  quando o antivírus inspeciona conexões HTTPS.
- Só aceita o arquivo se ele chegou inteiro (tamanho conferido).
Só usa a biblioteca padrão do Python (+ truststore, se disponível).
"""
from __future__ import annotations

import logging
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

USER_AGENT = "JARVIS-AI/1.0 (+downloader)"


def ssl_context() -> ssl.SSLContext:
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def friendly_error(exc: BaseException | None) -> str:
    if exc is None:
        return "Falha desconhecida no download."
    text = str(exc)
    low = text.lower()
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (401, 403):
            return f"O servidor recusou o download (HTTP {exc.code}). Tente baixar pelo navegador."
        if exc.code == 404:
            return "Arquivo não encontrado no servidor (HTTP 404)."
        return f"O servidor respondeu com erro HTTP {exc.code}."
    if "certificate" in low or "ssl" in low or "decrypt" in low or "descriptograf" in low or "tls" in low:
        return ("A conexão segura foi interrompida (possível antivírus/firewall inspecionando HTTPS ou internet instável). "
                "Tente de novo, desative a verificação HTTPS do antivírus temporariamente, ou use Baixar pelo navegador.")
    if "timed out" in low or "timeout" in low:
        return "A conexão ficou lenta demais e expirou. Tente de novo; o download continua de onde parou."
    if "getaddrinfo" in low or "name or service" in low or "nodename" in low or "no address" in low:
        return "Sem acesso à internet (não consegui encontrar o servidor)."
    if "espaço" in low or "no space" in low or "errno 28" in low:
        return "Sem espaço livre em disco."
    return f"Falha no download: {text[:200]}"


def _total_from(resp, have: int) -> int:
    cr = resp.headers.get("Content-Range")
    if cr:
        m = re.search(r"/(\d+)$", cr)
        if m:
            return int(m.group(1))
    length = resp.headers.get("Content-Length")
    return (int(length) + (have if resp.status == 206 else 0)) if length else 0


def download(
    url: str,
    dest: Path,
    state: dict[str, Any] | None = None,
    min_size: int = 1,
    retries: int = 8,
    timeout: float = 30,
    chunk_size: int = 1 << 20,
    backoff: float = 1.5,
) -> Path:
    """Baixa `url` para `dest`. Atualiza `state` com progress (0–1), done/total em bytes."""
    state = state if state is not None else {}
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    ctx = ssl_context()
    last_exc: BaseException | None = None

    for attempt in range(1, retries + 1):
        state["attempt"] = attempt
        have = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": USER_AGENT}
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                if have and resp.status == 200:
                    have = 0              # servidor ignorou o Range: recomeça
                total = _total_from(resp, have)
                state["total"] = total
                done = have
                with part.open("ab" if have else "wb") as fh:
                    while True:
                        block = resp.read(chunk_size)
                        if not block:
                            break
                        fh.write(block)
                        done += len(block)
                        state["done"] = done
                        if total:
                            state["progress"] = round(done / total, 4)
            size = part.stat().st_size
            if total and size < total:
                raise ConnectionError(f"download incompleto ({size} de {total} bytes)")
            if size < min_size:
                raise ConnectionError("o arquivo recebido é pequeno demais (download corrompido)")
            part.replace(dest)
            state.update(progress=1.0, done=size)
            return dest
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code == 416 and part.exists():
                # Já tínhamos o arquivo inteiro.
                if part.stat().st_size >= min_size:
                    part.replace(dest)
                    state.update(progress=1.0)
                    return dest
                part.unlink(missing_ok=True)
            elif exc.code in (401, 403, 404):
                break                      # não adianta insistir
        except Exception as exc:          # SSL, conexão resetada, timeout…
            last_exc = exc
        log.warning("Download falhou (tentativa %d/%d): %s", attempt, retries, last_exc)
        state["last_error"] = friendly_error(last_exc)
        if attempt < retries:
            time.sleep(min(backoff ** attempt, 20))
    raise ConnectionError(friendly_error(last_exc))
