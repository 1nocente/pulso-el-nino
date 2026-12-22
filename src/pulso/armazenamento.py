"""Camada de armazenamento: snapshots brutos com manifesto + tabelas Parquet tratadas.

- Escrita atômica (arquivo temporário + replace).
- Idempotente: chaves naturais garantidas com drop_duplicates na escrita.
- Manifesto JSON por coleta com hash SHA-256, URL, timestamp e tamanho.
- Snapshots de fontes pequenas (NOAA, ONS anual, INPE diário) cabem em
  data/bruto/; dados grandes de reanálise (Open-Meteo) só viram tratados.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
DATA = RAIZ / "data"
BRUTO = DATA / "bruto"
TRATADO = DATA / "tratado"


def agora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def escrever_atomico(caminho: Path, conteudo: bytes) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    with open(tmp, "wb") as f:
        f.write(conteudo)
    os.replace(tmp, caminho)


def salvar_snapshot(fonte: str, nome: str, conteudo: bytes, url: str,
                    coletado_em: str | None = None) -> dict:
    """Grava o arquivo bruto e uma linha de manifesto. Não sobrescreve histórico
    de manifesto: anexa em data/bruto/<fonte>/manifesto.jsonl."""
    coletado_em = coletado_em or agora_utc()
    pasta = BRUTO / fonte
    destino = pasta / nome
    escrever_atomico(destino, conteudo)
    entrada = {
        "fonte": fonte, "arquivo": nome, "url": url,
        "sha256": sha256(conteudo), "bytes": len(conteudo), "coletado_em_utc": coletado_em,
    }
    with open(pasta / "manifesto.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
    return entrada


def salvar_tratado(nome_tabela: str, df: pd.DataFrame, chave: list[str] | None = None,
                   fonte: str | None = None) -> Path:
    """Grava/atualiza uma tabela tratada em Parquet, de forma idempotente.

    Se a tabela já existe e há chave natural, faz merge e mantém a versão mais
    recente por chave (idempotência + preservação de revisões no bruto).
    """
    TRATADO.mkdir(parents=True, exist_ok=True)
    destino = TRATADO / f"{nome_tabela}.parquet"
    df = df.copy()
    if chave and destino.exists():
        antigo = pd.read_parquet(destino)
        # garante tipos de referência como string para o merge
        for k in chave:
            if k in antigo and k in df:
                antigo[k] = antigo[k].astype(str)
                df[k] = df[k].astype(str)
        combinado = pd.concat([antigo, df], ignore_index=True)
        combinado = combinado.drop_duplicates(subset=chave, keep="last")
        df = combinado
    elif chave:
        for k in chave:
            if k in df:
                df[k] = df[k].astype(str)
        df = df.drop_duplicates(subset=chave, keep="last")
    tmp = destino.with_suffix(".parquet.tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, destino)
    return destino


def ler_tratado(nome_tabela: str) -> pd.DataFrame:
    caminho = TRATADO / f"{nome_tabela}.parquet"
    if not caminho.exists():
        return pd.DataFrame()
    return pd.read_parquet(caminho)


def versao_dados() -> dict:
    """Metadados da última atualização de cada tabela tratada (para o painel)."""
    out = {}
    if TRATADO.exists():
        for p in sorted(TRATADO.glob("*.parquet")):
            st = p.stat()
            out[p.stem] = {
                "atualizado_em_utc": datetime.fromtimestamp(st.st_mtime, timezone.utc)
                                     .strftime("%Y-%m-%dT%H:%M:%SZ"),
                "bytes": st.st_size,
            }
    return out
