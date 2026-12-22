"""CHIRPS v3.0 — chuva mensal (0,05°) recorte América Latina (Climate Hazards Center, UCSB).

Verificado ao vivo em 2026-12-22:
- Diretório: https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/latam/tifs/
- Arquivo:   chirps-v3.0.AAAA.MM.tif (GeoTIFF float32, EPSG:4326, 0,05°, 1720x1900,
             bounds -120..-34 lon, -60..35 lat; nodata -9999)
- Último mês disponível no teste: 2026.11 (preliminar; final sai ~3ª semana do mês seguinte).
- Licença: Creative Commons Attribution 4.0 (CC BY 4.0) — atribuir "Climate Hazards Center, UCSB".

REGRA DO PROJETO: nunca guardar o raster global/recorte no repositório. O coletor
lê o GeoTIFF, extrai a chuva de cada cidade-sentinela (pixel do ponto + vizinhança
3x3), descarta o raster e guarda apenas o agregado (Parquet). O arquivo temporário
é removido ao final.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

import pandas as pd

BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/latam/tifs"
NODATA = -9999.0
ATRIBUICAO = "Climate Hazards Center, UCSB — CHIRPS v3.0 (CC BY 4.0)"
LICENCA = "CC BY 4.0"


def url_mes(ano: int, mes: int) -> str:
    return f"{BASE}/chirps-v3.0.{ano:04d}.{mes:02d}.tif"


def meses_disponiveis(conteudo_html: bytes) -> list[tuple[int, int]]:
    """Extrai a lista de (ano, mes) do índice HTML do diretório."""
    import re
    txt = conteudo_html.decode("utf-8", errors="replace")
    achados = set(re.findall(r"chirps-v3\.0\.(\d{4})\.(\d{2})\.tif", txt))
    return sorted((int(a), int(m)) for a, m in achados)


def extrair_cidades(conteudo_tif: bytes, cidades: list, referencia: str) -> pd.DataFrame:
    """Lê o GeoTIFF em memória e devolve chuva mensal (mm) por cidade-sentinela.

    O pixel é o do ponto; usa-se a vizinhança 3x3 e a mediana para reduzir ruído
    de borda (declarado). Nodata é ignorado — nunca vira zero.
    """
    import numpy as np
    import rasterio

    linhas = []
    with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tmp:
        tmp.write(conteudo_tif)
        caminho = Path(tmp.name)
    try:
        with rasterio.open(caminho) as src:
            for c in cidades:
                row, col = src.index(c.longitude, c.latitude)
                janela = src.read(1, window=((row - 1, row + 2), (col - 1, col + 2)))
                vals = janela[janela != NODATA].astype(float)
                vals = vals[np.isfinite(vals)]
                if vals.size == 0:
                    chuva = float("nan")
                else:
                    chuva = float(np.median(vals))
                linhas.append({
                    "cidade": c.codigo,
                    "referencia": referencia,
                    "chuva_mensal_mm": chuva,
                    "fonte": "chirps_v3",
                    "atribuicao": ATRIBUICAO,
                    "licenca": LICENCA,
                    "metodologia": "pixel do ponto + vizinhança 3x3, mediana; nodata ignorado",
                })
    finally:
        caminho.unlink(missing_ok=True)
    return pd.DataFrame(linhas)


def parsear_agregado(df: pd.DataFrame) -> pd.DataFrame:
    """Valida o agregado: chuva >= 0, sem duplicar cidade+mês."""
    d = df.copy()
    invalido = d["chuva_mensal_mm"].notna() & (d["chuva_mensal_mm"] < 0)
    d = d[~invalido]
    return d.drop_duplicates(["cidade", "referencia"], keep="last")
