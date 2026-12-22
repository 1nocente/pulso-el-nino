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
    "chirps_v3": 31,
}

# Defasagem típica de PUBLICAÇÃO (dias após o fim do período de referência) antes de
# o dado poder ser cobrado. É separada de "fim do período" e de "última coleta":
# - RONI/ONI: o valor de uma sobreposição de 3 meses sai ~15 dias após o fim do
#   trimestre (atraso típico 30–60 d contados do INÍCIO) → publicação esperada =
#   fim do trimestre + 15 d; tolerância de 45 d antes de chamar de ATRASADO
#   (o CPC publica o trimestre ~15–45 d após o fim; em 22/12/2026 o RONI de
#   SON/2026 tem atraso de 37 d → SAUDAVEL, não ATRASADO).
# - CHIRPS mensal: o produto final sai ~3–4 semanas após o fim do mês → fim + 35 d.
# - Semanal NOAA: ~4 d após o fim da semana; reanálise ERA5 (Open-Meteo): ~5 d;
#   ONS: D+1; INPE diário: D+1.
DEFASAGEM_PUBLICACAO_DIAS = {
    "noaa_roni": 15,
    "noaa_oni": 15,
    "noaa_semanal": 4,
    "open_meteo": 5,
    "ons": 1,
    "inpe_queimadas": 1,
    "chirps_v3": 35,
}

# Atraso tolerável (dias) além da publicação esperada antes de ATRASADO/DEGRADADO.
TOLERANCIA_ATRASO = {
    "noaa_roni": 45,
    "noaa_oni": 45,
    "noaa_semanal": 4,
    "open_meteo": 4,
    "ons": 2,
    "inpe_queimadas": 2,
    "chirps_v3": 15,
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
    elif atraso <= tol:
        estado = "SAUDAVEL"
    elif atraso <= tol * 2:
        estado = "ATRASADO"
    else:
        estado = "DEGRADADO"
    if rejeicao_pct > 20 and estado == "SAUDAVEL":
        estado = "DEGRADADO"
    return (estado, atraso)


# Fontes cuja referência YYYY-MM é uma sobreposição de 3 meses (trimestre centrado):
# RONI/ONI de "2026-10" cobre ago–out e só fecha em 2026-10-31.
FONTES_TRIMESTRAIS = {"noaa_roni", "noaa_oni"}


def fim_do_periodo(fonte: str, referencia: str) -> pd.Timestamp:
    """Fim do período que a referência cobre (UTC, meia-noite).

    - YYYY-MM (mensal/trimestral) → último dia do mês (o valor sai depois do fim)
    - YYYY-MM-DD → o próprio dia (semanal: semana centrada; diário: o dia)
    """
    ref = str(referencia)
    if len(ref) == 7:
        return pd.Timestamp(pd.Period(ref, freq="M").end_time.date(), tz="UTC")
    return pd.Timestamp(ref, tz="UTC")


def publicacao_esperada(fonte: str, referencia: str) -> pd.Timestamp:
    """Data em que o dado daquela referência é normalmente publicado.

    RONI/ONI: rótulo = mês CENTRAL da sobreposição de 3 meses. "2026-10" cobre
    ago–out (fim 2026-10-31) e sai ~15 dias depois → 2026-11-15.
    CHIRPS mensal: fim do mês + 35 d. Demais fontes: tabela.
    """
    dias = DEFASAGEM_PUBLICACAO_DIAS.get(fonte, 1)
    return fim_do_periodo(fonte, referencia) + pd.Timedelta(days=dias)


def avaliar_fonte(fonte: str, referencia: str | None, ultima_coleta_utc: str | None,
                  agora: datetime | None = None, sucesso_recente: bool = True) -> dict:
    """Estado NOC com as quatro datas separadas:
    `referencia`, `fim_periodo`, `publicacao_esperada`, `ultima_coleta_utc`.

    O atraso relevante é medido desde a PUBLICAÇÃO ESPERADA (não desde o início do
    período): RONI/ONI de SON/2026 (rótulo 2026-10, fim 2026-10-31, publicação
    esperada 2026-11-15) consultado em 2026-12-22 tem atraso de 37 dias → SAUDAVEL
    (tolerância 45 d). O atraso de 83 dias contado do INÍCIO do trimestre não é usado.
    """
    agora = agora or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=timezone.utc)
    base = {"fonte": fonte, "referencia": referencia, "fim_periodo": None,
            "publicacao_esperada": None, "ultima_coleta_utc": ultima_coleta_utc,
            "atraso_dias": None, "cadencia_esperada_dias": CADENCIA_DIAS.get(fonte, 1),
            "defasagem_publicacao_dias": DEFASAGEM_PUBLICACAO_DIAS.get(fonte, 1),
            "tolerancia_dias": TOLERANCIA_ATRASO.get(fonte, 3)}
    if referencia is None:
        base["estado"] = "INDISPONIVEL" if not sucesso_recente else "DESCONHECIDO"
        return base
    fim = fim_do_periodo(fonte, referencia)   # último dia do rótulo (trimestre termina no fim do mês central)
    pub = publicacao_esperada(fonte, referencia)
    atraso = (agora - pub.to_pydatetime()).total_seconds() / 86400.0
    tol = TOLERANCIA_ATRASO.get(fonte, 3)
    if not sucesso_recente:
        estado = "INDISPONIVEL"
    elif atraso <= tol:
        estado = "SAUDAVEL"      # dentro do prazo normal de publicação (atraso <= 0 ou <= tolerância)
    elif atraso <= tol * 2:
        estado = "ATRASADO"
    else:
        estado = "DEGRADADO"
    base.update({"fim_periodo": fim.date().isoformat(), "publicacao_esperada": pub.date().isoformat(),
                 "atraso_dias": round(atraso, 2),
                 "atraso_exibido_dias": round(max(0.0, atraso), 2),
                 "estado": estado})
    return base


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


# --- Frescor de dados "ao vivo" (tempo presente e avisos) -------------------
# Tolerância para o badge AO VIVO: < 15 min para clima (Open-Meteo current) e
# < 5 min para avisos do INMET (feed RSS com cache curto). Fora disso: DESATUALIZADO.
TOLERANCIA_AO_VIVO_MIN = {"open_meteo_current": 15, "inmet_avisos": 5}


def estado_frescor(fonte: str, emitido_em_utc: str | None,
                   coletado_em_utc: str | None = None,
                   agora: datetime | None = None) -> dict:
    """Classifica o frescor de uma observação "ao vivo".

    Devolve: estado ("AO_VIVO" | "DESATUALIZADO" | "SEM_DADO"), minutos_desde_coleta,
    minutos_desde_emissao, tolerancia_min, emitido_em_utc, coletado_em_utc.
    `minutos_desde_coleta` é o que vale para o badge (quando o sistema leu a fonte);
    a idade da emissão é informada à parte.
    """
    agora = agora or datetime.now(timezone.utc)
    tol = TOLERANCIA_AO_VIVO_MIN.get(fonte, 15)
    ref = _dt(coletado_em_utc) or _dt(emitido_em_utc)
    if ref is None:
        return {"estado": "SEM_DADO", "minutos_desde_coleta": None,
                "minutos_desde_emissao": None, "tolerancia_min": tol,
                "emitido_em_utc": emitido_em_utc, "coletado_em_utc": coletado_em_utc}
    desde_coleta = max(0.0, (agora - ref).total_seconds() / 60.0)
    emissao = _dt(emitido_em_utc)
    desde_emissao = max(0.0, (agora - emissao).total_seconds() / 60.0) if emissao else None
    estado = "AO_VIVO" if desde_coleta < tol else "DESATUALIZADO"
    return {"estado": estado, "minutos_desde_coleta": round(desde_coleta, 1),
            "minutos_desde_emissao": None if desde_emissao is None else round(desde_emissao, 1),
            "tolerancia_min": tol, "emitido_em_utc": emitido_em_utc,
            "coletado_em_utc": coletado_em_utc}


def _dt(valor: str | None) -> datetime | None:
    if not valor:
        return None
    try:
        d = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
