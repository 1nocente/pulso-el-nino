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
    # um arquivo tem UMA linha no manifesto (o hash mais recente); o histórico de
    # revisões de outro arquivo continua, mas não cresce por re-download do mesmo.
    manifesto = pasta / "manifesto.jsonl"
    linhas = []
    vistas: set[tuple] = set()
    if manifesto.exists():
        for ln in manifesto.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                e = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if e.get("arquivo") == nome:
                continue
            # dedupe: mesmo arquivo+fonte+timestamp (linha repetida) não entra duas vezes
            chave = (e.get("fonte"), e.get("arquivo"), e.get("coletado_em_utc"))
            if chave in vistas:
                continue
            vistas.add(chave)
            linhas.append(ln)
    linhas.append(json.dumps(entrada, ensure_ascii=False))
    manifesto.write_text("\n".join(linhas[-RETENCAO_MANIFESTO_LINHAS:]) + "\n", encoding="utf-8")
    return entrada


# Tabelas DERIVADAS: reconstruídas por inteiro a cada execução de reconstruir.py.
# Para elas, o arquivo é substituído (não acumula versões antigas) — evita
# crescimento ilimitado de derivados obsoletos.
TABELAS_DERIVADAS = {
    "clima_anomalias_cidade_dia", "metricas_regionais", "correlacao_defasagem",
    "correlacao_defasagem_longa", "chuva_mensal_spi", "modelos_metricas",
    "modelos_resumo", "indice_setor_dia", "saude_fontes", "incidentes",
    "clima_agora_cidade", "inmet_avisos",
}


def salvar_tratado(nome_tabela: str, df: pd.DataFrame, chave: list[str] | None = None,
                   fonte: str | None = None) -> Path:
    """Grava/atualiza uma tabela tratada em Parquet, de forma idempotente.

    Se a tabela já existe e há chave natural, faz merge e mantém a versão mais
    recente por chave (idempotência + preservação de revisões no bruto).
    Exceto tabelas derivadas (TABELAS_DERIVADAS), que são substituídas por inteiro.
    """
    TRATADO.mkdir(parents=True, exist_ok=True)
    destino = TRATADO / f"{nome_tabela}.parquet"
    df = df.copy()
    if chave and destino.exists() and nome_tabela not in TABELAS_DERIVADAS:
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


# ---------------------------------------------------------------------------
# Retenção: impede crescimento ilimitado do repositório.
# Política documentada em docs/operacao.md (seção "Retenção").
# ---------------------------------------------------------------------------
RETENCAO_SNAPSHOTS_DIAS = {
    "inpe": 30,        # CSV diário ~0,8 MB → mantém 30 dias (~24 MB)
    "noaa": 365,       # 3 arquivos pequenos por coleta; mantém o snapshot atual + 365 dias de manifesto
    "ons": 400,        # CSV anual (~150 KB) → mantém o ano corrente + anterior
    "inmet": 7,        # feed RSS (~170 KB por coleta) → mantém 7 dias
}
RETENCAO_PREVISOES_EMISSOES = 5       # guarda as 5 últimas emissões de previsão (7 dias cada)
RETENCAO_EXECUCOES_DIAS = 180         # execuções do pipeline: 180 dias
RETENCAO_MANIFESTO_LINHAS = 2000      # manifesto.jsonl: últimas 2000 linhas (por arquivo, 1 linha) por fonte


def aplicar_retencao(agora: pd.Timestamp | None = None) -> dict:
    """Aplica a política de retenção. Devolve o que foi removido (contagem/bytes).

    - data/bruto/inpe: remove CSVs com mais de RETENCAO_SNAPSHOTS_DIAS['inpe'] dias.
    - data/bruto/noaa e ons: mantém o snapshot atual; remove os mais antigos que o limite.
    - manifesto.jsonl: trunca para as últimas RETENCAO_MANIFESTO_LINHAS linhas.
    - previsao_cidade_dia: mantém só as RETENCAO_PREVISOES_EMISSOES emissões mais recentes.
    - execucoes_pipeline: mantém só os últimos RETENCAO_EXECUCOES_DIAS dias.
    Não toca em dados tratados históricos (enso, energia, fogo, chirps).
    """
    agora = agora or pd.Timestamp.now(tz="UTC")
    removidos = {"arquivos": 0, "bytes": 0, "linhas": 0}

    def _remover_antigos(fonte: str, dias: int) -> None:
        pasta = BRUTO / fonte
        if not pasta.exists():
            return
        limite = (agora - pd.Timedelta(days=dias)).timestamp()
        for p in pasta.iterdir():
            if p.name == "manifesto.jsonl" or p.suffix in (".jsonl",):
                continue
            if p.stat().st_mtime < limite:
                removidos["bytes"] += p.stat().st_size
                p.unlink()
                removidos["arquivos"] += 1

    for fonte, dias in RETENCAO_SNAPSHOTS_DIAS.items():
        _remover_antigos(fonte, dias)

    # manifesto: últimas N linhas
    for m in BRUTO.glob("*/manifesto.jsonl"):
        linhas = m.read_text(encoding="utf-8").splitlines()
        if len(linhas) > RETENCAO_MANIFESTO_LINHAS:
            removidos["linhas"] += len(linhas) - RETENCAO_MANIFESTO_LINHAS
            m.write_text("\n".join(linhas[-RETENCAO_MANIFESTO_LINHAS:]) + "\n", encoding="utf-8")

    # previsões: últimas N emissões
    cam = TRATADO / "previsao_cidade_dia.parquet"
    if cam.exists():
        d = pd.read_parquet(cam)
        if "emitido_em" in d.columns and d["emitido_em"].nunique() > RETENCAO_PREVISOES_EMISSOES:
            emissoes = sorted(d["emitido_em"].dropna().unique())[-RETENCAO_PREVISOES_EMISSOES:]
            d = d[d["emitido_em"].isin(emissoes)]
            tmp = cam.with_suffix(".parquet.tmp")
            d.to_parquet(tmp, index=False)
            os.replace(tmp, cam)

    # execuções: últimos N dias
    cam = TRATADO / "execucoes_pipeline.parquet"
    if cam.exists():
        d = pd.read_parquet(cam)
        if "inicio_utc" in d.columns and not d.empty:
            ini = pd.to_datetime(d["inicio_utc"], utc=True)
            limite = agora - pd.Timedelta(days=RETENCAO_EXECUCOES_DIAS)
            d2 = d[ini >= limite]
            if len(d2) != len(d):
                removidos["linhas"] += len(d) - len(d2)
                tmp = cam.with_suffix(".parquet.tmp")
                d2.to_parquet(tmp, index=False)
                os.replace(tmp, cam)
    return removidos
