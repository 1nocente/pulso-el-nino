"""NOAA/CPC — índices ENSO: RONI (mensal), ONI (mensal) e semanais Niño.

Formatos verificados ao vivo em 2026-12-22:
- RONI.ascii.txt: colunas SEAS YR ANOM (estação de 3 meses, ex.: DJF 1950 -1.19).
- oni.ascii.txt:  colunas SEAS YR TOTAL ANOM.
- wksst9120.for:  cabeçalho de texto, depois linhas "02SEP1981  20.6-0.1 ..." com
  SST e SSTA (anomalia) para Niño1+2, Niño3, Niño3.4 e Niño4. Os campos têm
  largura fixa de 5 caracteres e valores negativos podem colar no anterior.

Séries são revisáveis pela NOAA: o coletor grava o arquivo bruto versionado e o
manifesto (hash) de cada coleta, preservando o histórico de revisões.
"""

from __future__ import annotations

import re

import pandas as pd

URLS = {
    "roni": "https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt",
    "oni": "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt",
    "semanal": "https://www.cpc.ncep.noaa.gov/data/indices/wksst9120.for",
}

MESES = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

# Estações de 3 meses -> (primeiro mês, último mês). A referência é o mês central.
ESTACOES = {
    "DJF": (12, 2), "JFM": (1, 3), "FMA": (2, 4), "MAM": (3, 5),
    "AMJ": (4, 6), "MJJ": (5, 7), "JJA": (6, 8), "JAS": (7, 9),
    "ASO": (8, 10), "SON": (9, 11), "OND": (10, 12), "NDJ": (11, 1),
}
CENTRO = {
    "DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6,
    "JJA": 7, "JAS": 8, "ASO": 9, "SON": 10, "OND": 11, "NDJ": 12,
}


def _texto(conteudo: bytes) -> str:
    return conteudo.decode("utf-8", errors="replace")


def parsear_roni(conteudo: bytes) -> pd.DataFrame:
    """RONI: índice relativo da NOAA (referência de anomalias atual)."""
    linhas = []
    for ln in _texto(conteudo).splitlines():
        p = ln.split()
        if len(p) == 3 and p[0] in ESTACOES and p[1].isdigit():
            try:
                valor = float(p[2])
            except ValueError:
                continue
            ano = int(p[1])
            # NDJ 2025 cobre nov/2025–jan/2026; a referência é o mês central (dez/2025)
            linhas.append({"estacao": p[0], "ano": ano, "valor_c": valor})
    df = pd.DataFrame(linhas)
    if df.empty:
        raise ValueError("RONI sem linhas válidas")
    df["mes_central"] = df["estacao"].map(CENTRO)
    df["referencia"] = df.apply(lambda r: f"{r['ano']:04d}-{r['mes_central']:02d}", axis=1)
    return df[["referencia", "estacao", "ano", "valor_c"]].drop_duplicates("referencia")


def parsear_oni(conteudo: bytes) -> pd.DataFrame:
    """ONI: colunas SEAS YR TOTAL ANOM (anomalia em °C, base 30 anos)."""
    linhas = []
    for ln in _texto(conteudo).splitlines():
        p = ln.split()
        if len(p) == 4 and p[0] in ESTACOES and p[1].isdigit():
            try:
                total, anom = float(p[2]), float(p[3])
            except ValueError:
                continue
            linhas.append({"estacao": p[0], "ano": int(p[1]), "total_c": total, "valor_c": anom})
    df = pd.DataFrame(linhas)
    if df.empty:
        raise ValueError("ONI sem linhas válidas")
    df["mes_central"] = df["estacao"].map(CENTRO)
    df["referencia"] = df.apply(lambda r: f"{r['ano']:04d}-{r['mes_central']:02d}", axis=1)
    return df[["referencia", "estacao", "ano", "total_c", "valor_c"]].drop_duplicates("referencia")


_LINHA_SEMANAL = re.compile(r"^\s*(\d{2})([A-Z]{3})(\d{4})\s*(.+)$")


def _campos_fixos(resto: str) -> list[float]:
    """Extrai 8 números (SST, SSTA por 4 regiões) de largura 5, tolerando colagem."""
    # Insere espaço antes de sinais negativos colados: "20.6-0.1" -> "20.6 -0.1"
    normal = re.sub(r"(?<=[0-9.])-", " -", resto.strip())
    partes = normal.split()
    return [float(x) for x in partes]


def parsear_semanal(conteudo: bytes) -> pd.DataFrame:
    """Semanal Niño 1+2, 3, 3.4 e 4: SST e anomalia (SSTA) em °C."""
    regioes = ["nino12", "nino3", "nino34", "nino4"]
    linhas = []
    for ln in _texto(conteudo).splitlines():
        m = _LINHA_SEMANAL.match(ln)
        if not m:
            continue
        dia, mes, ano, resto = m.groups()
        if mes not in MESES:
            continue
        try:
            nums = _campos_fixos(resto)
        except ValueError:
            continue
        if len(nums) < 8:
            continue
        data = pd.Timestamp(year=int(ano), month=MESES[mes], day=int(dia))
        for i, reg in enumerate(regioes):
            sst, ssta = nums[2 * i], nums[2 * i + 1]
            linhas.append({
                "referencia": data.strftime("%Y-%m-%d"),
                "regiao": reg,
                "sst_c": sst,
                "valor_c": ssta,
            })
    df = pd.DataFrame(linhas)
    if df.empty:
        raise ValueError("semanal NOAA sem linhas válidas")
    return df.drop_duplicates(["referencia", "regiao"])


def buscar_e_parsear(conteudo_por_chave: dict[str, bytes]) -> pd.DataFrame:
    """Combina os três produtos num único DataFrame `enso_indices`."""
    partes = []
    if "roni" in conteudo_por_chave:
        d = parsear_roni(conteudo_por_chave["roni"])
        d["indice"] = "roni"
        partes.append(d[["indice", "referencia", "valor_c", "estacao"]])
    if "oni" in conteudo_por_chave:
        d = parsear_oni(conteudo_por_chave["oni"])
        d["indice"] = "oni"
        partes.append(d[["indice", "referencia", "valor_c", "estacao"]])
    if "semanal" in conteudo_por_chave:
        d = parsear_semanal(conteudo_por_chave["semanal"])
        d["indice"] = "semanal_" + d["regiao"]
        partes.append(d[["indice", "referencia", "valor_c"]])
    if not partes:
        raise ValueError("nenhum produto NOAA informado")
    out = pd.concat(partes, ignore_index=True)
    out["fonte"] = "noaa_cpc"
    return out
