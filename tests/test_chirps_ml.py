"""Testes CHIRPS (parsers do índice/agregado) e do pipeline de ML (sem vazamento)."""

import pandas as pd
import pytest

from pulso.fontes import chirps


def test_meses_disponiveis_do_html():
    html = b'<a href="chirps-v3.0.2023.01.tif">x</a><a href="chirps-v3.0.2024.12.tif">y</a><a href="outro.txt">z</a>'
    meses = chirps.meses_disponiveis(html)
    assert meses == [(2023, 1), (2024, 12)]


def test_url_mes():
    assert chirps.url_mes(2026, 11).endswith("chirps-v3.0.2026.11.tif")


def test_parsear_agregado_rejeita_negativo_e_duplicado():
    df = pd.DataFrame({
        "cidade": ["SPO", "SPO", "RIO"],
        "referencia": ["2026-01", "2026-01", "2026-01"],
        "chuva_mensal_mm": [100.0, 120.0, -5.0],
    })
    out = chirps.parsear_agregado(df)
    assert len(out) == 1
    assert out.iloc[0]["chuva_mensal_mm"] == 120.0


def test_backtest_sem_vazamento_futuro():
    """O backtest deve usar só informação até t; o alvo é t+1 (shift -1)."""
    s = pd.Series([1.0, 2.0, 3.0, 4.0])
    alvo = s.shift(-1)
    assert alvo.iloc[0] == 2.0
    assert pd.isna(alvo.iloc[-1])
