"""ONS Dados Abertos — EAR e ENA diários por subsistema.

Verificado ao vivo em 2026-12-22:
- Catálogo CKAN: https://dados.ons.org.br/api/3/action/package_show?id=<dataset>
- Recursos anuais CSV em https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/...
- EAR: id_subsistema;nom_subsistema;ear_data;ear_max_subsistema;
       ear_verif_subsistema_mwmes;ear_verif_subsistema_percentual
- ENA: id_subsistema;nom_subsistema;ena_data;ena_bruta_regiao_mwmed;
       ena_bruta_regiao_percentualmlt;ena_armazenavel_regiao_mwmed;
       ena_armazenavel_regiao_percentualmlt
- Licença: Creative Commons Atribuição (CC-BY).

Subsistemas são NE, N, SE, S (SIN). EAR/ENA não medem apagão e não podem ser
copiadas para as cinco regiões geográficas do IBGE.
"""

from __future__ import annotations

import io
import json

import pandas as pd

API_CKAN = "https://dados.ons.org.br/api/3/action/package_show"
BASE_S3 = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset"

DATASETS = {
    "ear": {"id": "ear-diario-por-subsistema", "pasta": "ear_subsistema_di",
            "prefixo": "EAR_DIARIO_SUBSISTEMA"},
    "ena": {"id": "ena-diario-por-subsistema", "pasta": "ena_subsistema_di",
            "prefixo": "ENA_DIARIO_SUBSISTEMA"},
}


def url_csv(tipo: str, ano: int) -> str:
    d = DATASETS[tipo]
    return f"{BASE_S3}/{d['pasta']}/{d['prefixo']}_{ano}.csv"


def url_catalogo(tipo: str) -> str:
    return f"{API_CKAN}?id={DATASETS[tipo]['id']}"


def anos_disponiveis(catalogo: bytes, tipo: str) -> list[int]:
    """Lê o catálogo CKAN e devolve os anos com recurso CSV."""
    d = json.loads(catalogo.decode("utf-8"))
    anos = set()
    prefixo = DATASETS[tipo]["prefixo"]
    for r in d.get("result", {}).get("resources", []):
        if r.get("format", "").upper() == "CSV" and prefixo in (r.get("url") or ""):
            try:
                anos.add(int(r["url"].rsplit("_", 1)[-1].split(".")[0]))
            except ValueError:
                continue
    return sorted(anos)


def parsear_ear(conteudo: bytes, coletado_em_utc: str) -> pd.DataFrame:
    d = pd.read_csv(io.BytesIO(conteudo), sep=";")
    esperadas = {"id_subsistema", "ear_data", "ear_verif_subsistema_mwmes",
                 "ear_verif_subsistema_percentual"}
    if not esperadas.issubset(d.columns):
        raise ValueError(f"EAR sem colunas esperadas: {esperadas - set(d.columns)}")
    out = pd.DataFrame({
        "data": d["ear_data"].astype(str),
        "subsistema": d["id_subsistema"].str.strip(),
        "subsistema_nome": d.get("nom_subsistema", d["id_subsistema"]).astype(str).str.strip(),
        "ear_percentual": pd.to_numeric(d["ear_verif_subsistema_percentual"], errors="coerce"),
        "ear_mwmes": pd.to_numeric(d["ear_verif_subsistema_mwmes"], errors="coerce"),
        "ear_max_mwmes": pd.to_numeric(d.get("ear_max_subsistema", pd.Series([None] * len(d))), errors="coerce"),
        "fonte": "ons",
        "coletado_em_utc": coletado_em_utc,
    })
    return out.drop_duplicates(["data", "subsistema"])


def parsear_ena(conteudo: bytes, coletado_em_utc: str) -> pd.DataFrame:
    d = pd.read_csv(io.BytesIO(conteudo), sep=";")
    esperadas = {"id_subsistema", "ena_data", "ena_bruta_regiao_mwmed",
                 "ena_bruta_regiao_percentualmlt", "ena_armazenavel_regiao_mwmed",
                 "ena_armazenavel_regiao_percentualmlt"}
    if not esperadas.issubset(d.columns):
        raise ValueError(f"ENA sem colunas esperadas: {esperadas - set(d.columns)}")
    out = pd.DataFrame({
        "data": d["ena_data"].astype(str),
        "subsistema": d["id_subsistema"].str.strip(),
        "ena_bruta_mwmed": pd.to_numeric(d["ena_bruta_regiao_mwmed"], errors="coerce"),
        "ena_bruta_pct_mlt": pd.to_numeric(d["ena_bruta_regiao_percentualmlt"], errors="coerce"),
        "ena_armazenavel_mwmed": pd.to_numeric(d["ena_armazenavel_regiao_mwmed"], errors="coerce"),
        "ena_armazenavel_pct_mlt": pd.to_numeric(d["ena_armazenavel_regiao_percentualmlt"], errors="coerce"),
        "fonte": "ons",
        "coletado_em_utc": coletado_em_utc,
    })
    return out.drop_duplicates(["data", "subsistema"])
