"""Open-Meteo — previsão (Forecast API) e histórico/reanálise (Archive API).

- Forecast: https://api.open-meteo.com/v1/forecast  (modelo numérico, não estação)
- Archive:  https://archive-api.open-meteo.com/v1/archive  (reanálise ERA5, ~5 dias de atraso)

Sem chave de API para uso não comercial. Limites públicos: ~10.000 chamadas/dia,
~5.000/hora, ~600/minuto. Atribuição obrigatória (CC BY 4.0). O ponto retornado
pode diferir da coordenada pedida: a API ajusta ao pixel do modelo (~0,25°).
"""

from __future__ import annotations

import json

import pandas as pd

URL_FORECAST = "https://api.open-meteo.com/v1/forecast"
URL_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"

DAILY = "precipitation_sum,temperature_2m_max,temperature_2m_min"


def montar_url_forecast(lat: float, lon: float, fuso: str, dias: int = 7) -> str:
    return (f"{URL_FORECAST}?latitude={lat}&longitude={lon}&daily={DAILY}"
            f"&timezone={fuso}&forecast_days={dias}")


def montar_url_archive(lat: float, lon: float, fuso: str, inicio: str, fim: str) -> str:
    return (f"{URL_ARCHIVE}?latitude={lat}&longitude={lon}&daily={DAILY}"
            f"&timezone={fuso}&start_date={inicio}&end_date={fim}")


def parsear_forecast(conteudo: bytes, cidade: str, emitido_em: str) -> pd.DataFrame:
    """Converte a resposta da Forecast API em linhas de `previsao_cidade_dia`."""
    d = json.loads(conteudo.decode("utf-8"))
    diario = d.get("daily") or {}
    datas = diario.get("time") or []
    if not datas:
        raise ValueError("resposta do Open-Meteo sem série diária")
    hoje = pd.Timestamp(datas[0])
    linhas = []
    for i, data in enumerate(datas):
        linhas.append({
            "cidade": cidade,
            "emitido_em": emitido_em,
            "valido_para": data,
            "horizonte_dias": i,
            "chuva_prevista_mm": _num(diario.get("precipitation_sum", [None] * len(datas))[i]),
            "temp_max_prevista_c": _num(diario.get("temperature_2m_max", [None] * len(datas))[i]),
            "temp_min_prevista_c": _num(diario.get("temperature_2m_min", [None] * len(datas))[i]),
            "modelo": "open-meteo forecast",
            "fonte": "open_meteo",
        })
    df = pd.DataFrame(linhas)
    df["latitude_modelo"] = d.get("latitude")
    df["longitude_modelo"] = d.get("longitude")
    df["elevacao_m"] = d.get("elevation")
    return df


def parsear_archive(conteudo: bytes, cidade: str, coletado_em_utc: str) -> pd.DataFrame:
    """Converte a resposta da Archive API em linhas de `clima_cidade_dia`."""
    d = json.loads(conteudo.decode("utf-8"))
    diario = d.get("daily") or {}
    datas = diario.get("time") or []
    if not datas:
        raise ValueError("resposta do Archive sem série diária")
    chuva = diario.get("precipitation_sum", [None] * len(datas))
    tmax = diario.get("temperature_2m_max", [None] * len(datas))
    tmin = diario.get("temperature_2m_min", [None] * len(datas))
    linhas = []
    for i, data in enumerate(datas):
        linhas.append({
            "cidade": cidade,
            "data_local": data,
            "chuva_mm": _num(chuva[i]),
            "temp_max_c": _num(tmax[i]),
            "temp_min_c": _num(tmin[i]),
            "tipo_dado": "reanalise",
            "fonte": "open_meteo",
            "coletado_em_utc": coletado_em_utc,
        })
    return pd.DataFrame(linhas)


def _num(v):
    """Converte para float; ausente continua ausente (nunca vira zero)."""
    if v is None:
        return float("nan")
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def motivo_ausencia(valor) -> str | None:
    """Registra o motivo quando um campo obrigatório está ausente."""
    if valor is None or (isinstance(valor, float) and valor != valor):
        return "sem dado na resposta da fonte"
    return None
