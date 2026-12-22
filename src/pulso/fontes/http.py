"""Cliente HTTP educado: timeout, tentativas limitadas, backoff exponencial.

Não registra headers nem credenciais em log. Usado por todos os conectores.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests

UA = "PulsoElNino/0.1 (projeto público de portfólio; https://github.com/)"


@dataclass
class Resposta:
    url: str
    status: int
    conteudo: bytes
    duracao_ms: int


class ErroFonte(RuntimeError):
    """Falha definitiva ao buscar uma fonte (após tentativas)."""


def obter(url: str, *, timeout: float = 60.0, tentativas: int = 3, pausa: float = 2.0) -> Resposta:
    """GET com retry limitado e backoff. Lança ErroFonte ao esgotar tentativas."""
    ultimo: Exception | None = None
    inicio = time.monotonic()
    for n in range(tentativas):
        try:
            r = requests.get(url, timeout=timeout, headers={"User-Agent": UA})
            if r.status_code == 200:
                return Resposta(url, r.status_code, r.content,
                                int((time.monotonic() - inicio) * 1000))
            if r.status_code in (400, 403, 404):
                raise ErroFonte(f"HTTP {r.status_code} em {url}")
            ultimo = ErroFonte(f"HTTP {r.status_code} em {url}")
        except ErroFonte:
            raise
        except Exception as e:  # timeout, DNS, conexão
            ultimo = e
        if n < tentativas - 1:
            time.sleep(pausa * (2 ** n))
    raise ErroFonte(f"falha ao buscar {url}: {ultimo}")
