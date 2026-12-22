"""Testes do índice experimental, incidentes (histerese/severidade) e boletim."""

from pulso import incidentes as inc
from pulso import indice as ind
from pulso import resumo


def test_normalizar_direcao():
    assert ind.normalizar(100, 0, 100, "alta_adversa") == 100.0
    assert ind.normalizar(0, 0, 100, "baixa_adversa") == 100.0
    assert ind.normalizar(50, 0, 100, "alta_adversa") == 50.0
    assert ind.normalizar(150, 0, 100, "alta_adversa") == 100.0  # clamp


def test_indice_cobertura_insuficiente():
    # falta componente essencial -> dados insuficientes, nunca verde
    res = ind.calcular("chuva_intensa", {
        "chuva_diaria_p99": {"valor": None, "score": None, "motivo": "sem p99"},
        "chuva_7d_percentil": {"valor": 10, "score": 40.0, "motivo": "ok"},
    })
    assert res["score"] is None
    assert res["nivel"] == "DADOS_INSUFICIENTES"


def test_indice_completo_e_nivel():
    res = ind.calcular("chuva_intensa", {
        "chuva_diaria_p99": {"valor": 100, "score": 80.0, "motivo": "ok"},
        "chuva_7d_percentil": {"valor": 200, "score": 60.0, "motivo": "ok"},
    })
    assert res["score"] == 72.0  # 0.6*80 + 0.4*60
    assert res["nivel"] == "ELEVADO"
    assert res["cobertura"] == 1.0


def test_indice_renormaliza_com_ausente_nao_essencial():
    # seca_calor_fogo: chuva (essencial 0.40) + dias_quentes (0.30) presentes, fogo (0.30) ausente
    res = ind.calcular("seca_calor_fogo", {
        "chuva_30d_percentil": {"valor": 10, "score": 90.0, "motivo": "ok"},
        "dias_quentes_p95": {"valor": 5, "score": 50.0, "motivo": "ok"},
        "focos_fogo_relativos": {"valor": None, "score": None, "motivo": "ausente"},
    })
    assert res["cobertura"] == 0.7
    # 0.7 < 0.8 -> insuficiente
    assert res["nivel"] == "DADOS_INSUFICIENTES"


def test_indice_monotonicidade():
    a = ind.calcular("chuva_intensa", {
        "chuva_diaria_p99": {"valor": 1, "score": 10.0, "motivo": ""},
        "chuva_7d_percentil": {"valor": 1, "score": 10.0, "motivo": ""},
    })
    b = ind.calcular("chuva_intensa", {
        "chuva_diaria_p99": {"valor": 2, "score": 90.0, "motivo": ""},
        "chuva_7d_percentil": {"valor": 2, "score": 90.0, "motivo": ""},
    })
    assert b["score"] > a["score"]


def test_severidade_atraso_mensal_nao_e_critica():
    # fonte mensal atrasada 1 dia -> INFO
    assert inc.severidade_atraso("noaa_roni", 1.0, 31) == "INFO"
    # fonte diária atrasada 10 dias -> CRITICA
    assert inc.severidade_atraso("ons", 10.0, 1) == "CRITICA"


def test_detector_histerese_e_deduplicacao():
    det = inc.DetectorEpisodio(escopo="SPO", tipo="chuva_extrema", entra=90, sai=70)
    assert det.atualizar(95, "d1")["evento"] == "abertura"
    assert det.atualizar(99, "d2") is None  # persistência não reabre (dedup)
    assert det.atualizar(75, "d3") is None  # acima da saída: continua aberto
    assert det.atualizar(60, "d4")["evento"] == "fechamento"
    assert det.atualizar(50, "d5") is None
    assert det.contador == 1


def test_boletim_contem_aviso():
    txt = resumo.gerar_boletim({"referencia_boletim": "2026-12-22",
                                "enso": {"roni": 2.15, "roni_ref": "2026-10", "fase": "EL_NINO"}})
    assert "Não é alerta oficial" in txt
    assert "EL_NINO" in txt
