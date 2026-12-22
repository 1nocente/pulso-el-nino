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
CURRENT = ("temperature_2m,relative_humidity_2m,apparent_temperature,"
           "precipitation,weather_code")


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


# --- Tempo presente (current) ------------------------------------------------
# Endpoint: a mesma Forecast API, com `current=...`. É **modelo numérico**, não
# estação e não reanálise: é a melhor estimativa de agora para o ponto pedido.
def montar_url_current(lat: float, lon: float, fuso: str) -> str:
    return (f"{URL_FORECAST}?latitude={lat}&longitude={lon}&current={CURRENT}"
            f"&timezone={fuso}")


def parsear_current(conteudo: bytes, cidade: str, coletado_em_utc: str) -> dict:
    """Converte a resposta `current` em um registro de observação imediata.

    Devolve dict com: cidade, emitido_em_utc (timestamp da leitura na fonte, em
    ISO UTC), temperatura_c, sensacao_c, umidade_pct, precipitacao_mm,
    weather_code, weather_texto, coletado_em_utc, lat_modelo, lon_modelo.
    """
    d = json.loads(conteudo.decode("utf-8"))
    cur = d.get("current") or {}
    if not cur or cur.get("time") is None:
        raise ValueError("resposta do Open-Meteo sem bloco 'current'")
    t = pd.Timestamp(cur["time"])
    if t.tzinfo is None:
        # a API devolve hora local do fuso pedido; converte para UTC
        fuso = d.get("timezone") or "UTC"
        t = t.tz_localize(fuso)
    emitido = t.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    code = cur.get("weather_code")
    return {
        "cidade": cidade,
        "emitido_em_utc": emitido,
        "temperatura_c": _num(cur.get("temperature_2m")),
        "sensacao_c": _num(cur.get("apparent_temperature")),
        "umidade_pct": _num(cur.get("relative_humidity_2m")),
        "precipitacao_mm": _num(cur.get("precipitation")),
        "weather_code": int(code) if code is not None else None,
        "weather_texto": texto_tempo(code),
        "coletado_em_utc": coletado_em_utc,
        "lat_modelo": d.get("latitude"),
        "lon_modelo": d.get("longitude"),
    }


# Códigos WMO (weather_code) — descrição curta em pt-BR
WMO = {
    0: "Céu limpo", 1: "Predominantemente limpo", 2: "Parcialmente nublado",
    3: "Nublado", 45: "Nevoeiro", 48: "Nevoeiro com geada",
    51: "Garoa fraca", 53: "Garoa moderada", 55: "Garoa intensa",
    56: "Garoa congelante fraca", 57: "Garoa congelante intensa",
    61: "Chuva fraca", 63: "Chuva moderada", 65: "Chuva intensa",
    66: "Chuva congelante fraca", 67: "Chuva congelante intensa",
    71: "Neve fraca", 73: "Neve moderada", 75: "Neve intensa",
    77: "Grãos de neve", 80: "Pancadas de chuva fracas", 81: "Pancadas de chuva moderadas",
    82: "Pancadas de chuva violentas", 85: "Pancadas de neve fracas",
    86: "Pancadas de neve intensas", 95: "Trovoada", 96: "Trovoada com granizo leve",
    99: "Trovoada com granizo forte",
}


def texto_tempo(code) -> str:
    try:
        return WMO.get(int(code), "Código WMO desconhecido")
    except (TypeError, ValueError):
        return "Código WMO desconhecido"
