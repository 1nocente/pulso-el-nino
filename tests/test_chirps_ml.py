"""Testes CHIRPS (parsers do índice/agregado) e do backtest real (sem vazamento)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from pulso.fontes import chirps

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))


def test_meses_disponiveis_do_html():
    html = b'<a href="chirps-v3.0.2023.01.tif">x</a><a href="chirps-v3.0.2024.12.tif">y</a><a href="outro.txt">z</a>'
    assert chirps.meses_disponiveis(html) == [(2023, 1), (2024, 12)]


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


def test_roni_publicado_ate_nao_usa_valor_do_futuro():
    """O RONI usado na origem t é o último JÁ PUBLICADO até o fim do mês t.

    RONI "2026-08" (JJA) só sai ~15/09; em 31/08 o mais recente publicado é o de
    julho (2026-07, MJJ). Em 30/09 já vale o de agosto. Sem vazamento de futuro.
    """
    import reconstruir as R
    roni = pd.DataFrame({
        "referencia": ["2026-06", "2026-07", "2026-08", "2026-09"],
        "valor_c": [0.97, 1.36, 1.69, 2.01],
    })
    roni["ref"] = roni["referencia"].astype(str)
    ref, valor = R._roni_publicado_ate(roni, "2026-08")
    assert ref == "2026-07" and valor == 1.36
    ref, valor = R._roni_publicado_ate(roni, "2026-09")
    assert ref == "2026-08" and valor == 1.69
    # mês muito anterior: nada publicado ainda
    ref, valor = R._roni_publicado_ate(roni, "2026-01")
    assert ref is None and valor is None


def test_backtest_real_detecta_sinal_e_respeita_ordem():
    """Roda o reconstruir_ml sobre dados sintéticos com sinal conhecido (anomalia
    = 10 * RONI publicado com defasagem real) e verifica que o modelo supera o
    baseline e que o backtest usa só o passado (corte cronológico 75/25)."""
    import reconstruir as R
    rng = np.random.default_rng(7)
    meses = [f"{2000 + i // 12}-{i % 12 + 1:02d}" for i in range(360)]
    roni_vals = rng.normal(0, 0.8, size=360)
    enso = pd.DataFrame({"indice": "roni", "referencia": meses, "valor_c": roni_vals})
    # sinal: anomalia de chuva segue o RONI publicado (defasagem real ~2 meses)
    roni_efetivo = np.roll(roni_vals, 2)
    chuva = pd.DataFrame({
        "cidade": "SPO", "referencia": meses,
        "anomalia_mm": 10.0 * roni_efetivo + rng.normal(0, 1.0, size=360),
    })
    orig_ler = R.arm.ler_tratado
    orig_salvar = R.arm.salvar_tratado
    try:
        R.arm.ler_tratado = lambda nome: {"chuva_mensal_spi": chuva, "enso_indices": enso}.get(nome, pd.DataFrame())
        R.arm.salvar_tratado = lambda *a, **k: None
        out = R.reconstruir_ml()
    finally:
        R.arm.ler_tratado = orig_ler
        R.arm.salvar_tratado = orig_salvar
    assert len(out) == 1
    assert out.iloc[0]["mae_modelo"] < out.iloc[0]["mae_baseline"]
    assert out.iloc[0]["venceu_baseline"] == True  # noqa: E712
    # o teste é os últimos 25% cronológicos: n_teste ~ 25% do total com features
    assert 60 <= out.iloc[0]["n_teste"] <= 100
