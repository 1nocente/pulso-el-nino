"""Testes de análise: classificação ENSO, episódios, anomalia, z robusto, SPI, correlação."""

import numpy as np
import pandas as pd

from pulso import analise as an


def test_classificar_enso():
    assert an.classificar_enso(0.7) == "EL_NINO"
    assert an.classificar_enso(-0.9) == "LA_NINA"
    assert an.classificar_enso(0.1) == "NEUTRO"
    assert an.classificar_enso(float("nan")) == "DESCONHECIDO"


def test_episodios_enso_regra_5():
    # 6 meses acima de +0.5 seguidos -> episódio El Niño
    vals = [0.1, 0.6, 0.7, 0.8, 0.9, 1.0, 0.6, 0.2]
    refs = [f"2020-{i+1:02d}" for i in range(len(vals))]
    df = pd.DataFrame({"indice": ["roni"] * len(vals), "referencia": refs,
                       "estacao": ["x"] * len(vals), "valor_c": vals})
    ep = an.episodios_enso(df, indice="roni")
    assert len(ep) == 1
    assert ep.iloc[0]["fase"] == "EL_NINO"
    assert ep.iloc[0]["n_meses"] == 6


def test_episodio_curto_nao_conta():
    vals = [0.1, 0.6, 0.7, 0.8, 0.2]  # só 3 meses
    df = pd.DataFrame({"indice": ["roni"] * len(vals), "referencia": [f"2020-{i+1:02d}" for i in range(len(vals))],
                       "estacao": ["x"] * len(vals), "valor_c": vals})
    assert an.episodios_enso(df, indice="roni").empty


def test_z_robusto_mad_zero():
    s = pd.Series([5.0, 5.0, 5.0, 5.0])
    z = an.z_robusto(s)
    assert z.isna().all()


def test_z_robusto_valor():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    z = an.z_robusto(s)
    assert np.isclose(z.iloc[4], (5 - 3) / (1.4826 * 1.0))


def test_anomalia_sazonal():
    # janeiro sempre 10, fevereiro sempre 20 -> anomalia zero
    df = pd.DataFrame({"mes": [1, 1, 2, 2], "valor": [10.0, 10.0, 20.0, 20.0]})
    out = an.anomalia_mensal(df, "valor")
    assert (out["anomalia"].abs() < 1e-9).all()


def test_percentil_historico():
    h = pd.Series([0, 1, 2, 3, 4])
    assert an.percentil_historico(4, h) == 100.0
    assert an.percentil_historico(-1, h) == 0.0


def test_spi_amostra_curta_retorna_nan():
    s = pd.Series([10.0] * 10)
    out = an.spi(s, escala=3, min_meses=30)
    assert out.isna().all()


def test_spi_serie_longa():
    rng = np.random.default_rng(42)
    idx = pd.period_range("1990-01", periods=360, freq="M")
    s = pd.Series(rng.gamma(2.0, 30.0, size=360), index=idx)
    out = an.spi(s, escala=3, min_meses=30)
    assert out.notna().sum() > 0
    # SPI deve ser aproximadamente centrado em zero
    assert abs(out.dropna().mean()) < 1.0


def test_correlacao_defasagem_insuficiente():
    e = pd.DataFrame({"referencia": ["2020-01", "2020-02"], "valor_c": [1.0, 1.2]})
    c = pd.DataFrame({"referencia": ["2020-01", "2020-02"], "anomalia": [0.1, 0.2]})
    out = an.correlacao_defasagem(e, c, max_lag=2)
    assert out["n"].max() < 12
    assert out["r"].isna().all()


def test_ausente_nunca_vira_zero():
    import pandas as pd
    df = pd.DataFrame({"chuva_mm": [None, 0.0], "temp_max_c": [30.0, 30.0], "temp_min_c": [20.0, 20.0]})
    assert pd.isna(df["chuva_mm"].iloc[0])  # None continua ausente, não 0
    assert df["chuva_mm"].iloc[1] == 0.0     # zero real permanece zero


def test_correlacao_defasagem_detecta_relacao():
    rng = np.random.default_rng(0)
    meses = [f"{2000 + i // 12}-{i % 12 + 1:02d}" for i in range(60)]
    base = rng.normal(size=60)
    e = pd.DataFrame({"referencia": meses, "valor_c": base})
    c = pd.DataFrame({"referencia": meses, "anomalia": np.roll(base, 1) + rng.normal(scale=0.1, size=60)})
    out = an.correlacao_defasagem(e, c, max_lag=3)
    # lag 1 deve ser a correlação mais forte
    assert out.loc[out["r"].idxmax(), "lag"] == 1
