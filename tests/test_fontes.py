"""Testes de parsers de fontes (fixtures reais e malformadas) e idempotência."""

import pandas as pd
import pytest

from pulso import armazenamento as arm
from pulso.fontes import inpe, noaa, ons, open_meteo
from pulso.qualidade import validar_clima, validar_enso


def test_parsear_roni_real(fixture_bytes):
    df = noaa.parsear_roni(fixture_bytes("roni_real.txt"))
    assert len(df) > 0
    assert df["valor_c"].notna().all()
    assert df["referencia"].str.match(r"^\d{4}-\d{2}$").all()


def test_parsear_roni_malformado(fixture_bytes):
    with pytest.raises(ValueError):
        noaa.parsear_roni(fixture_bytes("roni_malformado.txt"))


def test_parsear_oni_real(fixture_bytes):
    df = noaa.parsear_oni(fixture_bytes("oni_real.txt"))
    assert {"referencia", "valor_c", "total_c"}.issubset(df.columns)
    assert len(df) > 0


def test_parsear_oni_malformado(fixture_bytes):
    with pytest.raises(ValueError):
        noaa.parsear_oni(fixture_bytes("oni_malformado.txt"))


def test_parsear_semanal_real(fixture_bytes):
    df = noaa.parsear_semanal(fixture_bytes("semanal_real.for"))
    assert set(df["regiao"].unique()) == {"nino12", "nino3", "nino34", "nino4"}
    # valores negativos colados devem ser lidos corretamente
    assert df["valor_c"].abs().max() < 10


def test_parsear_semanal_malformado(fixture_bytes):
    with pytest.raises(ValueError):
        noaa.parsear_semanal(fixture_bytes("semanal_malformado.for"))


def test_parsear_ear_real(fixture_bytes):
    df = ons.parsear_ear(fixture_bytes("ear_real.csv"), "2026-12-22T00:00:00Z")
    assert {"data", "subsistema", "ear_percentual"}.issubset(df.columns)
    assert df["subsistema"].isin(["NE", "N", "SE", "S"]).all()
    assert not df.duplicated(["data", "subsistema"]).any()


def test_parsear_ena_real(fixture_bytes):
    df = ons.parsear_ena(fixture_bytes("ena_real.csv"), "2026-12-22T00:00:00Z")
    assert "ena_bruta_pct_mlt" in df.columns
    assert df["ena_bruta_mwmed"].notna().any()


def test_parsear_ear_malformado(fixture_bytes):
    with pytest.raises(ValueError):
        ons.parsear_ear(fixture_bytes("ear_malformado.csv"), "2026-12-22T00:00:00Z")


def test_parsear_focos_real(fixture_bytes):
    df = inpe.parsear_focos(fixture_bytes("focos_real.csv"), "2026-12-20")
    assert {"data", "estado", "bioma", "focos", "satelites_referencia"}.issubset(df.columns)
    assert df["focos"].sum() > 0


def test_parsear_focos_malformado(fixture_bytes):
    with pytest.raises(ValueError):
        inpe.parsear_focos(fixture_bytes("focos_malformado.csv"), "2026-12-20")


def test_parsear_forecast_real(fixture_bytes):
    df = open_meteo.parsear_forecast(fixture_bytes("forecast_real.json"), "SPO", "2026-12-22T00:00:00Z")
    assert df["horizonte_dias"].tolist() == [0, 1]
    assert df["modelo"].iloc[0] == "open-meteo forecast"


def test_parsear_forecast_malformado(fixture_bytes):
    with pytest.raises(ValueError):
        open_meteo.parsear_forecast(fixture_bytes("forecast_malformado.json"), "SPO", "x")


def test_url_inpe_dia():
    assert inpe.url_dia("2026-12-20").endswith("focos_diario_br_20261220.csv")


def test_validar_enso_rejeita_duplicado_e_fora():
    df = pd.DataFrame({
        "indice": ["roni", "roni", "roni"],
        "referencia": ["2026-01", "2026-01", "2026-02"],
        "valor_c": [1.0, 1.1, 99.0],
    })
    aceitos, rel = validar_enso(df)
    assert rel["rejeitados"] == 2
    assert len(aceitos) == 1


def test_validar_clima_rejeita_impossivel():
    df = pd.DataFrame({"chuva_mm": [1.0, -5.0], "temp_max_c": [30.0, 30.0], "temp_min_c": [20.0, 20.0]})
    aceitos, rel = validar_clima(df)
    assert rel["rejeitados"] == 1


def test_escrita_idempotente(tmp_path, monkeypatch):
    monkeypatch.setattr(arm, "TRATADO", tmp_path)
    df = pd.DataFrame({"indice": ["roni", "roni"], "referencia": ["2026-01", "2026-01"], "valor_c": [1.0, 1.2]})
    arm.salvar_tratado("t", df, chave=["indice", "referencia"])
    arm.salvar_tratado("t", df, chave=["indice", "referencia"])
    lido = arm.ler_tratado("t")
    assert len(lido) == 1  # sem duplicação
    assert lido["valor_c"].iloc[0] == 1.2  # versão mais recente preservada
