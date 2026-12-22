"""INPE Queimadas — focos de calor diários (CSV por dia, Brasil).

URL verificada ao vivo em 2026-12-22 (HTTP 200 para 20261220 e 20261221):
https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/focos_diario_br_AAAAMMDD.csv

Atenção: foco de calor é pixel quente detectado por satélite. Não é incêndio
confirmado nem área queimada. O campo `risco_fogo` é um índice do INPE por
foco, não uma probabilidade. Comparações entre dias exigem satélites
consistentes (a constelação disponível muda ao longo do tempo).
"""

from __future__ import annotations

import io

import pandas as pd

BASE = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil"


def url_dia(data_iso: str) -> str:
    """data_iso no formato AAAA-MM-DD -> URL do CSV diário."""
    a, m, d = data_iso.split("-")
    return f"{BASE}/focos_diario_br_{a}{m}{d}.csv"


def parsear_focos(conteudo: bytes, data_ref: str, parcial: bool = False) -> pd.DataFrame:
    """Agrega focos por estado e bioma; preserva satélites presentes.

    `parcial=True` marca o dia em andamento (arquivo do dia corrente ainda sendo
    preenchido pelo INPE). Linhas parciais NÃO entram em rankings nem comparações.
    """
    d = pd.read_csv(io.BytesIO(conteudo), low_memory=False)
    if "estado" not in d.columns or "bioma" not in d.columns:
        raise ValueError("CSV do INPE sem colunas estado/bioma")
    d["estado"] = d["estado"].astype(str).str.strip()
    d["bioma"] = d["bioma"].astype(str).str.strip().replace({"nan": "Não informado"})
    satelites = sorted(d.get("satelite", pd.Series([], dtype=str)).dropna().astype(str).unique().tolist())
    por = (d.groupby(["estado", "bioma"], dropna=False)
             .size().reset_index(name="focos"))
    por["data"] = data_ref
    por["satelites_referencia"] = ",".join(satelites)
    por["parcial"] = bool(parcial)
    por["fonte"] = "inpe_queimadas"
    return por[["data", "estado", "bioma", "focos", "satelites_referencia", "parcial", "fonte"]]


def resumo_por_estado(conteudo: bytes, data_ref: str) -> pd.DataFrame:
    d = parsear_focos(conteudo, data_ref)
    return d.groupby("estado", as_index=False)["focos"].sum()
