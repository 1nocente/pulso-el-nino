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
