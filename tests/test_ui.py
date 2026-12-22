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
    subs = [s.value for s in at.subheader]
    assert "Tempo presente — 15 cidades-sentinela" in subs
    assert "Alertas oficiais vigentes — INMET" in subs
    assert "Registros públicos da Defesa Civil (IDAP)" in subs
    html = " ".join(m.value for m in at.markdown)
    assert any(t in html for t in ("AO VIVO", "CACHE", "FALLBACK", "DESATUALIZADO"))
    assert len(at.expander) >= 1 or "Sem avisos vigentes na fonte oficial" in " ".join(
        i.value for i in at.info)
