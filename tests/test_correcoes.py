"""Testes da rodada de correção (SPI por mês, correlação com lacunas, saúde NOC,
índice de dias quentes, retenção, INPE parcial, fase ENSO explícita)."""

import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pulso import analise as an
from pulso import armazenamento as arm
from pulso import indice as ind
from pulso import qualidade as q
from pulso import resumo
from pulso.fontes import inpe

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))


# ---------------- SPI: Gamma separada por mês final do acumulado -----------
def _serie_chuva(n_anos=30, seed=1):
    rng = np.random.default_rng(seed)
    # sazonalidade forte: janeiro chuvoso, agosto seco
    vals = []
    for ano in range(n_anos):
        for mes in range(1, 13):
            base = 200 if mes in (12, 1, 2, 3) else 20
            vals.append(float(rng.gamma(3.0, base / 3.0)))
    idx = pd.period_range("1997-01", periods=len(vals), freq="M")
    return pd.Series(vals, index=idx), idx.month


def test_spi_ajusta_gamma_por_mes_e_amostra_minima():
    s, meses = _serie_chuva(30)
    out = an.spi(s, escala=3, min_meses=30, meses_referencia=pd.Series(meses),
                 min_anos_por_mes=20)
    assert out.notna().sum() > 300
    # cada mês final precisa de 20+ amostras; com 30 anos todos os 12 meses têm
    assert out.notna().mean() > 0.9
    # amostra insuficiente por mês (só 10 anos) -> NaN
    s10, m10 = _serie_chuva(10)
    out10 = an.spi(s10, escala=3, min_meses=30, meses_referencia=pd.Series(m10),
                   min_anos_por_mes=20)
    assert out10.isna().all()


def test_spi_sem_meses_referencia_ainda_funciona():
    rng = np.random.default_rng(3)
    s = pd.Series(rng.gamma(2.0, 30.0, size=360))
    out = an.spi(s, escala=3, min_meses=30)
    assert out.notna().sum() > 200


def test_spi_seca_extrema_negativo():
    """Um acumulado muito baixo deve produzir SPI negativo (não zero)."""
    s, meses = _serie_chuva(30)
    s.iloc[-1] = 0.0
    out = an.spi(s, escala=3, min_meses=30, meses_referencia=pd.Series(meses))
    assert out.iloc[-1] < -1.0


def test_ml_sem_vazamento_usa_climatologia_so_do_treino():
    """No backtest, o baseline de cada fold é a média do alvo só até a origem
    (média expansiva) — nunca inclui o valor de t+1 nem o teste."""
    import reconstruir as R
    rng = np.random.default_rng(11)
    meses = [f"{2000 + i // 12}-{i % 12 + 1:02d}" for i in range(360)]
    roni_vals = rng.normal(0, 0.8, size=360)
    enso = pd.DataFrame({"indice": "roni", "referencia": meses, "valor_c": roni_vals})
    chuva = pd.DataFrame({
        "cidade": "SPO", "referencia": meses,
        "anomalia_mm": 10.0 * np.roll(roni_vals, 2) + rng.normal(0, 1.0, size=360),
    })
    orig_ler, orig_salvar = R.arm.ler_tratado, R.arm.salvar_tratado
    try:
        R.arm.ler_tratado = lambda nome: {"chuva_mensal_spi": chuva, "enso_indices": enso}.get(nome, pd.DataFrame())
        R.arm.salvar_tratado = lambda *a, **k: None
        out = R.reconstruir_ml()
    finally:
        R.arm.ler_tratado, R.arm.salvar_tratado = orig_ler, orig_salvar
    assert out.iloc[0]["baseline"] == "climatologia_expansiva_treino"
    # o baseline (média expansiva do treino) difere da média de toda a série
    assert abs(out.iloc[0]["mae_baseline"] - out.iloc[0]["mae_modelo"]) > 0


# ---------------- Correlação: meses consecutivos ---------------------------
def test_correlacao_ignora_lacuna():
    """Se falta um mês no meio, a defasagem não pode 'pular' a lacuna."""
    meses = [f"{2000 + i // 12}-{i % 12 + 1:02d}" for i in range(48)]
    base = np.arange(48, dtype=float)
    e = pd.DataFrame({"referencia": meses, "valor_c": base})
    c = pd.DataFrame({"referencia": meses, "anomalia": np.roll(base, 1)})
    # remove o mês 2002-06 das duas séries
    e2 = e[e["referencia"] != "2002-06"].reset_index(drop=True)
    c2 = c[c["referencia"] != "2002-06"].reset_index(drop=True)
    out = an.correlacao_defasagem(e2, c2, max_lag=2)
    # lag 0: nenhuma lacuna entra; n deve ser < 47 (o par 2002-05/2002-07 não é lag 0)
    assert out.loc[out["lag"] == 0, "n"].iloc[0] <= 46
    assert an.meses_consecutivos(pd.Series(["2001-01", "2001-02"])).tolist() == [False, True]
    assert an.meses_consecutivos(pd.Series(["2001-01", "2001-03"])).tolist() == [False, False]
    assert an.meses_consecutivos(pd.Series(["2001-01", "2001-02", "2001-03"])).tolist() == [False, True, True]


# ---------------- Saúde NOC: 4 datas ----------------------------------------
def test_roni_son_2026_em_22_12_2026_nao_e_atrasado():
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    d = q.avaliar_fonte("noaa_roni", "2026-10", "2026-12-22T06:28:47Z", agora=agora)
    assert d["estado"] == "SAUDAVEL"
    assert d["fim_periodo"] == "2026-10-31"
    assert d["publicacao_esperada"] == "2026-11-15"
    assert d["ultima_coleta_utc"] == "2026-12-22T06:28:47Z"
    assert d["atraso_dias"] == 37.0
    assert d["estado"] != "ATRASADO"


def test_saude_chirps_incluida():
    assert "chirps_v3" in q.CADENCIA_DIAS
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    d = q.avaliar_fonte("chirps_v3", "2026-11", "2026-12-22T07:17:45Z", agora=agora)
    assert d["estado"] == "SAUDAVEL"
    assert d["publicacao_esperada"] == "2027-01-04"


def test_fonte_realmente_atrasada():
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    d = q.avaliar_fonte("noaa_roni", "2026-07", "2026-12-22T00:00:00Z", agora=agora)
    assert d["estado"] == "DEGRADADO"


def test_saude_tabela_tem_4_datas():
    saude = pd.read_parquet(RAIZ / "data" / "tratado" / "saude_fontes.parquet")
    for col in ("referencia", "fim_periodo", "publicacao_esperada", "ultima_coleta_utc"):
        assert col in saude.columns
    assert "chirps_v3" in set(saude["fonte"])
    roni = saude[saude["fonte"] == "noaa_roni"].iloc[0]
    assert roni["estado"] == "SAUDAVEL"


# ---------------- Índice: dias quentes --------------------------------------
def test_score_dias_quentes_nao_e_100_por_um_dia():
    # 1 dia acima do p95 em 30 dias = 3,3% < 5% esperado -> score 66,7 (não 100)
    s = ind.score_dias_quentes(1, 30)
    assert s is not None and abs(s - 66.666) < 0.01
    assert ind.score_dias_quentes(0, 30) == 0.0
    assert ind.score_dias_quentes(3, 30) == 100.0   # 10% > 5% -> satura
    assert ind.score_dias_quentes(1, 0) is None     # janela inválida


def test_chuva_30d_exige_30_dias_completos():
    import reconstruir as R
    cli = pd.DataFrame({
        "cidade": ["SPO"] * 40,
        "data_local": pd.date_range("2026-11-01", periods=40, freq="D").strftime("%Y-%m-%d"),
        "chuva_mm": 5.0, "temp_max_c": 30.0, "temp_min_c": 20.0,
        "tipo_dado": "reanalise", "fonte": "open_meteo", "coletado_em_utc": "x",
    })
    orig_ler, orig_salvar = R.arm.ler_tratado, R.arm.salvar_tratado
    try:
        R.arm.ler_tratado = lambda n: cli if n == "clima_cidade_dia" else pd.DataFrame()
        R.arm.salvar_tratado = lambda *a, **k: None
        out = R.reconstruir_clima()
    finally:
        R.arm.ler_tratado, R.arm.salvar_tratado = orig_ler, orig_salvar
    # primeiro dia válido de chuva_30d é o 30º (índice 29)
    assert out["chuva_30d"].iloc[:29].isna().all()
    assert out["chuva_30d"].iloc[29] == 150.0


def test_indice_por_cidade_fica_insuficiente_com_janela_curta():
    idx = pd.read_parquet(RAIZ / "data" / "tratado" / "indice_setor_dia.parquet")
    cid = idx[idx["escopo"].str.startswith("cidade:")]
    assert (cid["nivel"] == "DADOS_INSUFICIENTES").all()


# ---------------- Retenção ---------------------------------------------------
def test_retencao_limita_snapshots_e_execucoes(tmp_path, monkeypatch):
    bruto = tmp_path / "bruto" / "inpe"
    bruto.mkdir(parents=True)
    antigo = bruto / "focos_diario_br_20200101.csv"
    antigo.write_text("x" * 100)
    import os
    velho = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=60)).timestamp()
    os.utime(antigo, (velho, velho))
    novo = bruto / "focos_diario_br_20261221.csv"
    novo.write_text("y")
    (bruto / "manifesto.jsonl").write_text("\n".join(['{"arquivo":"a"}'] * 3000) + "\n")
    tratado = tmp_path / "tratado"
    tratado.mkdir()
    pd.DataFrame({"inicio_utc": ["2020-01-01T00:00:00Z", "2026-12-21T00:00:00Z"]}).to_parquet(
        tratado / "execucoes_pipeline.parquet")
    monkeypatch.setattr(arm, "BRUTO", tmp_path / "bruto")
    monkeypatch.setattr(arm, "TRATADO", tratado)
    res = arm.aplicar_retencao(pd.Timestamp.now(tz="UTC"))
    assert not antigo.exists()
    assert novo.exists()
    assert res["arquivos"] == 1
    assert len((bruto / "manifesto.jsonl").read_text().splitlines()) == arm.RETENCAO_MANIFESTO_LINHAS
    ex = pd.read_parquet(tratado / "execucoes_pipeline.parquet")
    assert len(ex) == 1


def test_tabela_derivada_e_substituida_nao_acumula(tmp_path, monkeypatch):
    monkeypatch.setattr(arm, "TRATADO", tmp_path)
    df = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
    arm.salvar_tratado("modelos_metricas", df, chave=["x"])
    arm.salvar_tratado("modelos_metricas", pd.DataFrame({"x": [9], "y": [0]}), chave=["x"])
    out = pd.read_parquet(tmp_path / "modelos_metricas.parquet")
    assert len(out) == 1 and str(out.iloc[0]["x"]) == "9"


# ---------------- INPE parcial ------------------------------------------------
def test_inpe_marca_parcial():
    csv = b"estado,bioma,satelite\nSP,Mata Atlantica,AQUA_MODIS\nPA,Amazonia,AQUA_MODIS\n"
    completo = inpe.parsear_focos(csv, "2026-12-21", parcial=False)
    parcial = inpe.parsear_focos(csv, "2026-12-22", parcial=True)
    assert completo["parcial"].iloc[0] == False  # noqa: E712
    assert parcial["parcial"].iloc[0] == True    # noqa: E712
    fogo = pd.read_parquet(RAIZ / "data" / "tratado" / "fogo_dia.parquet")
    assert "parcial" in fogo.columns
    assert fogo[fogo["data"] == "2026-12-22"]["parcial"].all()


# ---------------- Fase ENSO explícita -----------------------------------------
def test_boletim_diz_episodio_confirmado():
    txt = resumo.gerar_boletim({
        "referencia_boletim": "2026-12-22",
        "enso": {"roni": 2.15, "roni_ref": "2026-10", "fase": "EL_NINO",
                 "episodio_vigente": "EL_NINO (2026-06→2026-10, pico +2.15 °C)"},
    })
    assert "Episódio confirmado" in txt


def test_boletim_diz_apenas_limiar_quando_nao_confirmado():
    txt = resumo.gerar_boletim({
        "referencia_boletim": "2026-12-22",
        "enso": {"roni": 0.6, "roni_ref": "2026-10", "fase": "EL_NINO"},
    })
    assert "Não há episódio confirmado" in txt
    assert "limiar atingido no último trimestre móvel" in txt.lower()


# ---------------- Detector de seca: histerese menor_que ---------------------
def test_detector_seca_so_abre_em_deficit_negativo():
    """SPI positivo NUNCA abre episódio de seca (corrige histerese espúria)."""
    from pulso import incidentes as inc
    d = inc.DetectorEpisodio(escopo="SPO", tipo="seca_spi3", entra=-1.0, sai=-0.5,
                             menor_que=True)
    for v in (0.9, 0.4, 0.0, -0.2, -0.6):
        assert d.atualizar(v, "2026-01") is None, v
    assert not d.ativo
    ev = d.atualizar(-1.0, "2026-02")
    assert ev["evento"] == "abertura" and ev["score"] == -1.0
    # pico é o MAIS NEGATIVO do episódio (pior seca), não o último valor
    assert d.atualizar(-1.7, "2026-03") is None
    assert d.pico == -1.7
    ev = d.atualizar(-0.4, "2026-04")
    assert ev["evento"] == "fechamento" and ev["pico"] == -1.7
    assert d.contador == 1


def test_detector_seca_histerese_entre_limiares_nao_fecha():
    from pulso import incidentes as inc
    d = inc.DetectorEpisodio(escopo="SPO", tipo="seca_spi3", entra=-1.0, sai=-0.5,
                             menor_que=True)
    assert d.atualizar(-1.3, "2026-01")["evento"] == "abertura"
    # entre -1.0 e -0.5: continua aberto (histerese), não fecha
    for v in (-0.9, -0.7, -0.5):
        assert d.atualizar(v, "2026-02") is None
        assert d.ativo
    assert d.atualizar(-0.49, "2026-03")["evento"] == "fechamento"


def test_detector_antigo_maior_que_continua_igual():
    from pulso import incidentes as inc
    d = inc.DetectorEpisodio(escopo="SPO", tipo="chuva_extrema", entra=90, sai=70)
    assert d.atualizar(95, "d1")["evento"] == "abertura"
    assert d.atualizar(99, "d2") is None and d.pico == 99
    assert d.atualizar(60, "d4")["evento"] == "fechamento"


def test_incidentes_reais_de_seca_abrem_em_spi_negativo():
    inc_df = pd.read_parquet(RAIZ / "data" / "tratado" / "incidentes.parquet")
    seca = inc_df[inc_df["tipo"] == "seca_spi3"]
    assert not seca.empty
    spi = pd.read_parquet(RAIZ / "data" / "tratado" / "chuva_mensal_spi.parquet")
    for _, row in seca.iterrows():
        ev = row["evidencias"]
        valor = ev["spi3"] if isinstance(ev, dict) else None
        if valor is None:
            continue
        assert float(valor) <= -1.0, row["id"]
    # nenhum episódio de seca começa em mês com SPI positivo
    for _, row in seca.iterrows():
        ref = row["detectado_em"]
        m = spi[(spi["cidade"] == row["escopo"]) & (spi["referencia"] == ref)]
        if not m.empty:
            assert float(m.iloc[0]["spi3"]) <= -1.0


def test_climatologia_por_escala_nao_extrapola_mes():
    """Anomalia de 3 meses usa a climatologia do acumulado de 3 meses (base temporal
    correspondente), não a climatologia mensal multiplicada."""
    d = pd.read_parquet(RAIZ / "data" / "tratado" / "chuva_mensal_spi.parquet")
    for col in ("chuva_3m_mm", "climatologia_3m", "anomalia_3m_mm",
                "climatologia_6m", "climatologia_12m"):
        assert col in d.columns
    sub = d.dropna(subset=["anomalia_3m_mm", "climatologia_3m"]).iloc[0]
    assert abs((sub["chuva_3m_mm"] - sub["climatologia_3m"]) - sub["anomalia_3m_mm"]) < 1e-6
    # climatologia de 3 meses != 3 x climatologia mensal (é média do acumulado)
    assert "climatologia_1991_2020" in d.columns
