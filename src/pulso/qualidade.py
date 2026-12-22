"""Contratos de qualidade, saúde das fontes (estado NOC) e registro de execuções.

Estados de saúde são calculados pela expectativa de cada fonte, não por um
único limiar genérico. Uma fonte mensal atrasada um dia não fica indisponível.
Um campo ausente NUNCA é preenchido com zero: permanece ausente e, quando o
dado é opcional, o registro é aceito com motivo de ausência registrado.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

# Cadência esperada em dias entre referências (para fonte de referência diária/mensal/semanal)
CADENCIA_DIAS = {
    "noaa_roni": 31,
    "noaa_oni": 31,
    "noaa_semanal": 7,
    "open_meteo": 1,
    "ons": 1,
    "inpe_queimadas": 1,
}

# Atraso tolerável (dias) antes de marcar ATRASADO / DEGRADADO, por cadência.
# Fontes mensais da NOAA (RONI/ONI) são publicadas no início do mês seguinte
# (defasagem típica de ~30–60 dias): tolerância de 60 dias reflete isso.
# Semanais: a NOAA publica o índice semanal com ~3–5 dias de defasagem.
# Open-Meteo é reanálise ERA5, ~5 dias de atraso; ONS publica D+1 (tolerância 2);
# INPE diário (tolerância 3).
TOLERANCIA_ATRASO = {
    "noaa_roni": 60,
    "noaa_oni": 60,
    "noaa_semanal": 10,
    "open_meteo": 8,
    "ons": 3,
    "inpe_queimadas": 3,
}

ESTADOS = ("SAUDAVEL", "ATRASADO", "DEGRADADO", "INDISPONIVEL", "DESCONHECIDO")


def agora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dias_desde(data_iso: str, agora: datetime | None = None) -> float:
    agora = agora or datetime.now(timezone.utc)
    d = pd.Timestamp(data_iso)
    if d.tzinfo is None:
        d = d.tz_localize("UTC")
    return (agora - d.to_pydatetime()).total_seconds() / 86400.0


def estado_saude(fonte: str, ultima_coleta_valida: str | None,
                 agora: datetime | None = None,
                 sucesso_recente: bool = True,
                 rejeicao_pct: float = 0.0) -> tuple[str, float | None]:
    """Devolve (estado, atraso_dias). Regra transparente e por cadência."""
    if ultima_coleta_valida is None:
        return ("INDISPONIVEL" if not sucesso_recente else "DESCONHECIDO", None)
    atraso = dias_desde(ultima_coleta_valida, agora)
    tol = TOLERANCIA_ATRASO.get(fonte, 3)
    if not sucesso_recente:
        return ("INDISPONIVEL", atraso)
    if atraso <= tol:
        estado = "SAUDAVEL"
    elif atraso <= tol * 2:
        estado = "ATRASADO"
    else:
        estado = "DEGRADADO"
    if rejeicao_pct > 20 and estado == "SAUDAVEL":
        estado = "DEGRADADO"
    return (estado, atraso)


def validar_enso(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Valida o DataFrame de índices ENSO; devolve (aceitos, relatório)."""
    total = len(df)
    motivos = []
    aceito = pd.Series(True, index=df.index)
    if df["indice"].isna().any():
        aceito &= df["indice"].notna()
        motivos.append("indice ausente")
    if df["valor_c"].isna().any():
        aceito &= df["valor_c"].notna()
        motivos.append("valor_c ausente")
    # Faixa física plausível de anomalia (°C)
    fora = df["valor_c"].abs() > 10
    if fora.any():
        aceito &= ~fora
        motivos.append("valor fora da faixa plausível")
    dup = df.duplicated(["indice", "referencia"], keep="last")
    if dup.any():
        aceito &= ~dup
        motivos.append("duplicado")
    aceitos = df[aceito].copy()
    rel = {"lidos": total, "aceitos": len(aceitos), "rejeitados": total - len(aceitos),
           "motivos": motivos}
    return aceitos, rel


def validar_clima(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    total = len(df)
    aceito = pd.Series(True, index=df.index)
    motivos = []
    # Faixas físicas: chuva >=0, tmax/tmin plausíveis
    if "chuva_mm" in df:
        inv = df["chuva_mm"].notna() & (df["chuva_mm"] < 0)
        aceito &= ~inv
    if "temp_max_c" in df:
        inv = df["temp_max_c"].notna() & ((df["temp_max_c"] > 60) | (df["temp_max_c"] < -30))
        aceito &= ~inv
    if "temp_min_c" in df:
        inv = df["temp_min_c"].notna() & ((df["temp_min_c"] > 50) | (df["temp_min_c"] < -40))
        aceito &= ~inv
    if (aceito == False).any():  # noqa: E712
        motivos.append("valor fora da faixa física")
    aceitos = df[aceito].copy()
    return aceitos, {"lidos": total, "aceitos": len(aceitos),
                     "rejeitados": total - len(aceitos), "motivos": motivos}


def registro_execucao(fonte: str, workflow: str, inicio_utc: str, fim_utc: str,
                      status: str, rel: dict, erro_codigo: str | None = None,
                      erro_resumo: str | None = None, **extra) -> dict:
    return {
        "id": f"{fonte}-{inicio_utc}-{extra.get('sufixo', '')}".rstrip("-"),
        "fonte": fonte,
        "workflow": workflow,
        "inicio_utc": inicio_utc,
        "fim_utc": fim_utc,
        "status": status,
        "registros_lidos": rel.get("lidos", 0),
        "registros_aceitos": rel.get("aceitos", 0),
        "registros_rejeitados": rel.get("rejeitados", 0),
        "erro_codigo": erro_codigo,
        "erro_resumo": erro_resumo,
    }
