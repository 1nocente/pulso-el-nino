"""Testes da página "Brasil agora": tempo presente (Open-Meteo current),
avisos oficiais do INMET (RSS), expiração de alertas e frescor (badges)."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from pulso import qualidade as q
from pulso.fontes import inmet, open_meteo

RAIZ = Path(__file__).resolve().parents[1]
APP = (RAIZ / "app.py").read_text(encoding="utf-8")


# --- RSS do INMET -----------------------------------------------------------
def test_parsear_rss_inmet_real(fixture_bytes):
    avisos = inmet.parsear_rss(fixture_bytes("inmet_rss_amostra.xml"), "2026-12-22T15:00:00Z")
    assert len(avisos) == 4
    a = avisos[0]
    assert a["evento"] == "Tempestade"
    assert a["severidade"] in inmet.SEVERIDADES
    assert a["inicio_utc"].endswith("Z") and a["fim_utc"].endswith("Z")
    # o texto é o da fonte (não editado por nós)
    assert a["descricao"].startswith("INMET publica aviso iniciando em:")
    assert "Serrana" in a["areas"]
    assert a["areas"].startswith("Serrana")  # prefixo "Aviso para as Áreas:" removido
    assert a["link_grafico"].startswith("https://avisos.inmet.gov.br/")
    assert a["coletado_em_utc"] == "2026-12-22T15:00:00Z"


def test_parsear_rss_rejeita_conteudo_invalido():
    with pytest.raises(ValueError):
        inmet.parsear_rss(b"<html><body>sem rss</body></html>")


def test_parsear_rss_vazio_e_valido():
    vazio = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>Avisos</title>'
             b"</channel></rss>")
    assert inmet.parsear_rss(vazio) == []


# --- expiração de alertas ---------------------------------------------------
def test_vigencia_por_intervalo():
    a = {"inicio_utc": "2026-12-22T09:00:00Z", "fim_utc": "2026-12-22T23:59:00Z"}
    assert inmet.esta_vigente(a, datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc)) is True
    # antes do início: ainda não vigente
    assert inmet.esta_vigente(a, datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc)) is False
    # fim exclusivo: no instante do fim já expirou
    assert inmet.esta_vigente(a, datetime(2026, 12, 22, 23, 59, tzinfo=timezone.utc)) is False
    assert inmet.esta_vigente(a, datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc)) is False


def test_vigencia_sem_datas_nao_e_vigente():
    assert inmet.esta_vigente({}, datetime(2026, 12, 22, 15, tzinfo=timezone.utc)) is False


def test_marcar_vigencia_separa_vigentes_e_expirados(fixture_bytes):
    avisos = inmet.parsear_rss(fixture_bytes("inmet_rss_amostra.xml"), "2026-12-22T15:00:00Z")
    agora = datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc)
    inmet.marcar_vigencia(avisos, agora)
    assert sum(a["vigente"] for a in avisos) == 2
    assert sum(a["expirado"] for a in avisos) == 2
    for a in avisos:
        assert a["vigente"] is (not a["expirado"])
    # resumo por severidade considera só os vigentes
    cont = inmet.resumo_por_severidade(avisos)
    assert sum(cont.values()) == 2
    assert set(cont) == set(inmet.SEVERIDADES)


# --- tempo presente (Open-Meteo current) ------------------------------------
def test_parsear_current_open_meteo(fixture_bytes):
    reg = open_meteo.parsear_current(fixture_bytes("current_real.json"), "SPO",
                                     "2026-12-22T15:00:00Z")
    assert reg["cidade"] == "SPO"
    assert reg["emitido_em_utc"].endswith("Z")
    assert reg["coletado_em_utc"] == "2026-12-22T15:00:00Z"
    assert reg["weather_texto"] and reg["weather_texto"] != "Código WMO desconhecido"


def test_url_current_usa_bloco_current_e_nao_reanalise():
    url = open_meteo.montar_url_current(-23.55, -46.63, "America/Sao_Paulo")
    assert url.startswith(open_meteo.URL_FORECAST)
    assert "current=temperature_2m,relative_humidity_2m,apparent_temperature" in url
    assert "weather_code" in url
    assert "archive-api" not in url


def test_parsear_current_sem_bloco_levanta_erro():
    with pytest.raises(ValueError):
        open_meteo.parsear_current(json.dumps({"daily": {}}).encode(), "SPO", "2026-12-22T15:00:00Z")


# --- frescor / badges -------------------------------------------------------
def test_frescor_dentro_e_fora_da_tolerancia():
    agora = datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc)
    vivo = q.estado_frescor("open_meteo_current", "2026-12-22T14:45:00Z",
                            "2026-12-22T14:50:00Z", agora)
    assert vivo["estado"] == "AO_VIVO" and vivo["tolerancia_min"] == 15
    atrasado = q.estado_frescor("open_meteo_current", "2026-12-22T14:00:00Z",
                                "2026-12-22T14:30:00Z", agora)
    assert atrasado["estado"] == "DESATUALIZADO"
    assert atrasado["minutos_desde_coleta"] == 30.0


def test_tolerancia_do_inmet_e_cinco_minutos():
    agora = datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc)
    ok = q.estado_frescor("inmet_avisos", "2026-12-22T14:57:00Z",
                          "2026-12-22T14:57:00Z", agora)
    assert ok["estado"] == "AO_VIVO" and ok["tolerancia_min"] == 5
    velho = q.estado_frescor("inmet_avisos", "2026-12-22T14:50:00Z",
                             "2026-12-22T14:50:00Z", agora)
    assert velho["estado"] == "DESATUALIZADO"
    sem = q.estado_frescor("inmet_avisos", None, None, agora)
    assert sem["estado"] == "SEM_DADO"


# --- página no app ----------------------------------------------------------
def test_pagina_brasil_agora_existe_no_app():
    from pulso import ui_tema as ui
    assert '"Brasil agora"' in APP
    # textos/estados que vivem no app + no sistema visual (paleta única)
    juntos = APP + ui.CSS + repr(ui.COR_FRESCOR)
    for termo in ("AO_VIVO", "DESATUALIZADO", "FALLBACK", "Registros públicos da Defesa Civil",
                  "Sem avisos vigentes na fonte oficial", "interceptação direta de sinal de celular",
                  "bloco `current`", "ttl=120", "TIMEOUT_REDE_S", "urllib.request"):
        assert termo in juntos, termo
    assert "IDAP" in APP


def test_app_tem_dez_paginas():
    trecho = APP.split("paginas = [")[1].split("]")[0]
    paginas = [p.strip().strip('"') for p in trecho.replace("\n", " ").split(",")]
    assert len(paginas) == 10, paginas
    assert "Brasil agora" in paginas


def test_brasil_agora_nao_interpola_nem_cria_alerta():
    """A página exibe marcadores pontuais e reproduz o texto da fonte."""
    bloco = APP.split('elif pagina == "Brasil agora":')[1].split("# 2. Monitor ENSO")[0]
    assert "scatter_map" in bloco
    assert "Sem interpolação" in bloco
    assert "não cria nem edita alertas" in bloco
    # nunca afirmar risco zero
    assert "risco zero" in bloco.lower()  # aparece apenas na frase que nega
    assert "não significa risco zero" in bloco.lower()


# --- busca ao vivo, cache e fallback (rodada de correção) -------------------
def test_busca_ao_vivo_e_cache_curto_no_app():
    assert "urllib.request" in APP and "TIMEOUT_REDE_S" in APP
    assert "def _busca_open_meteo_current" in APP and "def _busca_inmet_rss" in APP
    assert "def tempo_agora" in APP and "def avisos_inmet" in APP
    assert "FALLBACK" in APP and "CACHE" in APP


def test_fallback_rotula_dado_antigo_e_nao_vende_tempo_real():
    bloco = APP.split('elif pagina == "Brasil agora":')[1].split("# 2. Monitor ENSO")[0]
    assert "fallback" in bloco
    assert "não é tempo real" in bloco


def test_atraso_negativo_vira_zero_dias_em_dia():
    from pulso import qualidade as q
    from datetime import datetime, timezone
    r = q.avaliar_fonte("chirps_v3", "2026-11", "2026-12-22T14:00:00Z",
                        agora=datetime(2026, 12, 22, 15, tzinfo=timezone.utc),
                        sucesso_recente=True)
    assert r["atraso_dias"] < 0
    assert r["atraso_exibido_dias"] == 0.0


def test_texto_de_atraso_nao_mostra_negativo():
    assert "atraso_exibido_dias" in APP
    assert "Em dia (próxima publicação esperada em" in APP
