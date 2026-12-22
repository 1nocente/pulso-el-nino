"""Testes de consistência visual: paleta única de risco usada em todas as páginas."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
APP = (RAIZ / "app.py").read_text(encoding="utf-8")


def test_paleta_unica_de_risco_definida():
    assert "COR_RISCO" in APP
    for nivel in ("BAIXO", "MODERADO", "ELEVADO", "MUITO_ELEVADO", "DADOS_INSUFICIENTES"):
        assert nivel in APP, nivel
    # as cores são as mesmas do CSS/badge (sem paleta duplicada divergente)
    assert APP.count("def cor_risco") == 1 and APP.count("def badge_risco") == 1


def test_legenda_de_risco_na_sidebar():
    assert "Legenda de risco" in APP
    assert "badge_risco" in APP.split("Legenda de risco")[1][:400]


def test_nivel_do_indice_usa_paleta():
    assert "cor_risco(v)" in APP


def test_aviso_obrigatorio_presente():
    assert "Não é alerta oficial" in APP


# --- Renderização das 10 páginas (AppTest) ----------------------------------
import pytest  # noqa: E402

PAGINAS = ["Visão geral", "Brasil agora", "Monitor ENSO", "Monitor Brasil",
           "Inteligência ambiental", "Energia", "Centro de incidentes",
           "Observabilidade dos dados", "Laboratório ML", "Metodologia e fontes"]


@pytest.mark.parametrize("pagina", PAGINAS)
def test_pagina_renderiza_sem_excecao(pagina):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=180)
    at.run()
    at.sidebar.radio[0].set_value(pagina).run()
    assert not at.exception, [str(e.value)[:300] for e in at.exception]


def test_pagina_brasil_agora_mostra_secoes_e_badges():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=180)
    at.run()
    at.sidebar.radio[0].set_value("Brasil agora").run()
    html = " ".join(m.value for m in at.markdown)
    for titulo in ("Tempo presente", "Alertas oficiais vigentes", "Registros públicos da Defesa Civil"):
        assert titulo in html, titulo
    assert any(t in html for t in ("AO VIVO", "CACHE", "FALLBACK", "DESATUALIZADO"))
    assert len(at.expander) >= 1 or "Sem avisos vigentes na fonte oficial" in " ".join(
        i.value for i in at.info)


# --- Sistema visual (redesign NOC) -----------------------------------------
def test_ui_tema_e_paleta_unica():
    from pulso import ui_tema as ui
    for chave in ("fundo", "superficie", "borda", "texto", "quente", "frio", "ok", "atencao", "critico"):
        assert chave in ui.COR, chave
    # semáforo coerente: ok/atencao/critico existem nos estados e nos frescores
    assert ui.COR_ESTADO["SAUDAVEL"] == ui.COR["ok"]
    assert ui.COR_ESTADO["ATRASADO"] == ui.COR["atencao"]
    assert ui.COR_ESTADO["DEGRADADO"] == ui.COR["critico"]
    assert ui.COR_FRESCOR["FALLBACK"] == ui.COR["atencao"]
    # DADOS_INSUFICIENTES nunca é verde
    assert ui.COR_RISCO["DADOS_INSUFICIENTES"] != ui.COR["ok"]


def test_css_unico_e_componentes_reutilizaveis():
    from pulso import ui_tema as ui
    css = ui.css()
    assert css.count("<style") == 1 and css.count("</style>") == 1
    assert ".noc-hero" in css and ".noc-kpi-value" in css and ".badge" in css
    assert "@media (max-width: 820px)" in css
    # os componentes devolvem HTML com as classes do tema
    assert "noc-kpi-value" in ui.kpi("Rótulo", "1.0", unidade="°C", contexto="ctx")
    assert "badge" in ui.selo("OK", "#3ddc97")
    assert "noc-empty" in ui.estado_vazio("◌", "Sem dado", "explica")
    assert "noc-section" in ui.secao("Título", "sub")


def test_selo_nao_depende_so_da_cor():
    from pulso import ui_tema as ui
    for estado in ("SAUDAVEL", "ATRASADO", "DEGRADADO", "DADOS_INSUFICIENTES"):
        html = ui.selo_status(estado, "#123456")
        assert estado.replace("_", " ") in html
        assert "aria-hidden" in html  # ícone + texto, cor nunca é o único sinal


def test_tema_oficial_configurado():
    cfg = (RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'base = "dark"' in cfg
    assert 'backgroundColor = "#07111f"' in cfg
    assert "primaryColor" in cfg


def test_app_usa_um_unico_bloco_de_estilo():
    assert APP.count("st.markdown(ui.css()") == 1
    assert "<style>" not in APP.split("ui.css()")[1]


def test_hero_mobile_nao_usa_imagem_com_texto():
    """No celular o fundo do cabeçalho é o recorte do mapa, sem texto do banner."""
    from pulso import ui_tema as ui
    assert ui.banner_mapa_data_uri().startswith("data:image/webp;base64,")
    assert ui.banner_mapa_data_uri() != ui.banner_data_uri()
    css = ui.css()
    assert ".noc-hero-img-mobile" in css
    assert APP.count("noc-hero-img-mobile") == 1
    # o recorte do mapa tem que existir e ser menor que o banner inteiro
    banner = RAIZ / "docs" / "assets" / "banner_dashboard.webp"
    mapa = RAIZ / "docs" / "assets" / "banner_mapa.webp"
    assert mapa.exists() and mapa.stat().st_size < banner.stat().st_size
