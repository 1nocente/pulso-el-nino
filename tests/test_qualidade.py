"""Testes de saúde das fontes (estado por cadência) e contratos gerais."""

from datetime import datetime, timezone

import pandas as pd

from pulso import qualidade as q


def test_estado_saude_saudavel():
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    estado, atraso = q.estado_saude("ons", "2026-12-21", agora)
    assert estado == "SAUDAVEL"
    assert atraso < 3


def test_estado_saude_mensal_atrasada_um_dia_nao_e_indisponivel():
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    # referência mensal 2026-11 (1º do mês) -> ~51 dias; tolerância mensal 60 -> saudável
    estado, _ = q.estado_saude("noaa_roni", "2026-11-01", agora)
    assert estado == "SAUDAVEL"


def test_estado_saude_atrasado():
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    estado, _ = q.estado_saude("ons", "2026-12-15", agora)  # 7 dias > tol 3, <= 6? não: 7>6 -> degradado
    assert estado == "DEGRADADO"


def test_estado_saude_sem_dado():
    estado, atraso = q.estado_saude("ons", None, sucesso_recente=False)
    assert estado == "INDISPONIVEL"
    assert atraso is None


def test_registro_execucao():
    r = q.registro_execucao("ons", "coleta-brasil", "2026-12-22T00:00:00Z",
                            "2026-12-22T00:01:00Z", "SUCESSO", {"lidos": 10, "aceitos": 9, "rejeitados": 1})
    assert r["registros_lidos"] == 10
    assert r["registros_rejeitados"] == 1
    assert "ons-2026-12-22T00:00:00Z" == r["id"]


def test_dias_desde():
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    assert q.dias_desde("2026-12-21", agora) == 1.0
