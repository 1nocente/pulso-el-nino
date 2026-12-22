"""Análise científica descritiva: classificação ENSO, episódios, anomalias,
percentis, SPI e correlação com defasagem.

Todas as funções são puras (recebem DataFrame, devolvem DataFrame/valor) para
serem testáveis e reprodutíveis. Nenhuma transformação pesada roda na UI.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

# --- Classificação ENSO ---------------------------------------------------
# Limiares oficiais NOAA/CPC para ONI: ±0,5 °C em 5 sobreposições consecutivas.
# Para RONI a NOAA aplica os mesmos limiares (±0,5 °C) sobre o índice relativo.
LIMIAR_ENSO = 0.5
SOBREPOSICOES = 5


def classificar_enso(valor: float) -> str:
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return "DESCONHECIDO"
    if valor >= LIMIAR_ENSO:
        return "EL_NINO"
    if valor <= -LIMIAR_ENSO:
        return "LA_NINA"
    return "NEUTRO"


def episodios_enso(serie: pd.DataFrame, coluna_valor: str = "valor_c",
                   indice: str | None = None) -> pd.DataFrame:
    """Identifica episódios de El Niño / La Niña segundo a regra das 5 sobreposições.

    serie: DataFrame com colunas `referencia` (YYYY-MM), `estacao` e valor.
    Devolve um DataFrame de episódios (fase, inicio, fim, pico, n_meses).
    """
    d = serie.copy()
    if indice:
        d = d[d["indice"] == indice]
    d = d.sort_values("referencia").reset_index(drop=True)
    if d.empty:
        return pd.DataFrame(columns=["fase", "inicio", "fim", "pico", "n_meses"])
    vals = d[coluna_valor].to_numpy(dtype=float)
    refs = d["referencia"].tolist()

    def fase(v: float) -> int:
        return 1 if v >= LIMIAR_ENSO else (-1 if v <= -LIMIAR_ENSO else 0)

    episodios = []
    i = 0
    n = len(vals)
    while i < n:
        f = fase(vals[i])
        if f == 0:
            i += 1
            continue
        # janela de 5 sobreposições consecutivas
        if i + SOBREPOSICOES <= n and all(fase(vals[j]) == f for j in range(i, i + SOBREPOSICOES)):
            j = i + SOBREPOSICOES
            while j < n and fase(vals[j]) == f:
                j += 1
            seg = vals[i:j]
            episodios.append({
                "fase": "EL_NINO" if f > 0 else "LA_NINA",
                "inicio": refs[i],
                "fim": refs[j - 1],
                "pico": float(seg.max() if f > 0 else seg.min()),
                "n_meses": j - i,
            })
            i = j
        else:
            i += 1
    return pd.DataFrame(episodios)


# --- Climatologia, anomalias, percentis -----------------------------------
def climatologia_mensal(df: pd.DataFrame, coluna_valor: str,
                        coluna_mes: str = "mes") -> pd.DataFrame:
    """Média e desvio por mês do ano (climatologia sazonal)."""
    return (df.groupby(coluna_mes)[coluna_valor]
              .agg(media="mean", desvio="std", n="count").reset_index())


def anomalia_mensal(df: pd.DataFrame, coluna_valor: str, coluna_mes: str = "mes") -> pd.DataFrame:
    """Anomalia = valor − média climatológica do mês do ano (mesmo período)."""
    clim = climatologia_mensal(df, coluna_valor, coluna_mes).rename(columns={"media": "climatologia"})
    out = df.merge(clim[[coluna_mes, "climatologia"]], on=coluna_mes, how="left")
    out["anomalia"] = out[coluna_valor] - out["climatologia"]
    return out


def z_robusto(valores: pd.Series) -> pd.Series:
    """Z robusto = (x − mediana) / (1,4826 × MAD). MAD zero -> NaN (documentado)."""
    med = valores.median()
    mad = (valores - med).abs().median()
    if not mad or math.isnan(mad) or mad == 0:
        return pd.Series([np.nan] * len(valores), index=valores.index)
    return (valores - med) / (1.4826 * mad)


def percentil_historico(valor: float, historico: pd.Series) -> float:
    """Percentil empírico (0–100) de um valor dentro de um histórico."""
    h = historico.dropna()
    if len(h) == 0:
        return float("nan")
    return float((h <= valor).mean() * 100.0)


# --- SPI (experimental, por mês final do acumulado) -----------------------
SPI_MIN_ANOS_POR_MES = 20  # amostra mínima por mês calendário (meses finais distintos)


def spi(chuva_mensal: pd.Series, escala: int = 3, min_meses: int = 30,
        meses_referencia: pd.Series | None = None,
        min_anos_por_mes: int = SPI_MIN_ANOS_POR_MES) -> pd.Series:
    """SPI **experimental** (não oficial) na escala dada.

    Método (McKee et al. 1993; Guttman 1999): acumulado móvel de `escala` meses e
    transformação para Normal(0,1) ajustando uma **Gamma de 2 parâmetros separada
    para cada mês final do acumulado** (jan, fev, ...), com correção de Thom para a
    probabilidade de zero. Cada mês precisa de amostra suficiente
    (`min_anos_por_mes` valores distintos); senão o SPI daquele mês fica NaN.
    Retorna NaN quando a amostra é insuficiente — nunca inventa SPI com série curta.

    Não foi validado contra o produto do Climate Hazards Center: por isso o nome
    público é "índice experimental de seca (SPI)".
    """
    from scipy import stats

    x = chuva_mensal.astype(float)
    acum = x.rolling(escala, min_periods=escala).sum()
    if meses_referencia is None:
        # deriva o mês final do acumulado a partir do índice de datas, se houver
        try:
            meses_referencia = pd.Series(pd.to_datetime(x.index).month, index=x.index)
        except (TypeError, ValueError):
            meses_referencia = pd.Series([(i % 12) + 1 for i in range(len(x))], index=x.index)
    meses = pd.Series(meses_referencia).astype(int).values
    out = pd.Series([np.nan] * len(x), index=x.index, dtype=float)
    validos = acum.dropna()
    if len(validos) < min_meses:
        return out
    for mes in sorted(set(meses)):
        mask = (meses == mes) & acum.notna().values
        vals = acum[mask]
        if len(vals) < min_anos_por_mes:
            continue
        p0 = float((vals == 0).sum()) / len(vals)
        positivos = vals[vals > 0]
        if len(positivos) < 10:
            continue
        a, _, escala_g = stats.gamma.fit(positivos, floc=0)
        for idx, v in vals.items():
            if v <= 0:
                p = p0 / 2.0 if p0 > 0 else 1e-6
            else:
                p = p0 + (1 - p0) * stats.gamma.cdf(v, a, scale=escala_g)
            p = min(max(p, 1e-6), 1 - 1e-6)
            out[idx] = stats.norm.ppf(p)
    return out


def meses_consecutivos(referencias) -> pd.Series:
    """True quando a referência YYYY-MM é exatamente o mês seguinte à anterior.

    Usado antes de aplicar defasagem: uma lacuna nunca vira defasagem errada.
    """
    refs = pd.to_datetime(pd.Series(list(referencias)).astype(str) + "-01")
    dif = refs.diff().dt.days
    return dif.eq(31) | dif.eq(30) | dif.eq(29) | dif.eq(28)


# --- Correlação com defasagem (ENSO × clima) ------------------------------
def correlacao_defasagem(enso: pd.DataFrame, clima: pd.DataFrame,
                         coluna_enso: str = "valor_c", coluna_clima: str = "anomalia",
                         max_lag: int = 6) -> pd.DataFrame:
    """Correlação de Pearson entre o índice ENSO (mês t) e a anomalia climática
    no mês t+lag, controlando parcialmente a sazonalidade por remoção da média
    mensal. Devolve r, n e p-valor (aprox. normal) por defasagem.

    Associação não é causalidade; amostra pequena e autocorrelação inflam
    significância. Usar como exploração, nunca como prova.
    """
    from scipy import stats

    e = enso[["referencia", coluna_enso]].dropna().copy()
    c = clima[["referencia", coluna_clima]].dropna().copy()
    e["referencia"] = e["referencia"].astype(str)
    c["referencia"] = c["referencia"].astype(str)
    # garante meses consecutivos antes da defasagem: lacuna não vira defasagem errada
    e = e.sort_values("referencia")
    c = c.sort_values("referencia")
    e = e[meses_consecutivos(e["referencia"]).values]
    c = c[meses_consecutivos(c["referencia"]).values]
    # remoção da média mensal (sazonalidade) em ambas as séries
    e["mes"] = e["referencia"].str[5:7]
    c["mes"] = c["referencia"].str[5:7]
    e["e_res"] = e[coluna_enso] - e.groupby("mes")[coluna_enso].transform("mean")
    c["c_res"] = c[coluna_clima] - c.groupby("mes")[coluna_clima].transform("mean")
    base = e[["referencia", "e_res"]].merge(c[["referencia", "c_res"]], on="referencia", how="inner")
    base = base.sort_values("referencia").reset_index(drop=True)
    linhas = []
    consec = meses_consecutivos(base["referencia"]).values
    for lag in range(0, max_lag + 1):
        s = base["e_res"].shift(lag)
        # só pares em que os `lag` meses entre t e t+lag existem na série
        janela_ok = pd.Series(consec).rolling(lag + 1, min_periods=lag + 1).sum().eq(lag + 1).values \
            if lag > 0 else consec
        par = pd.DataFrame({"e": s, "c": base["c_res"]})
        par = par[janela_ok].dropna()
        n = len(par)
        if n < 12:
            linhas.append({"lag": lag, "r": np.nan, "n": n, "p": np.nan})
            continue
        r, p = stats.pearsonr(par["e"], par["c"])
        linhas.append({"lag": lag, "r": float(r), "n": n, "p": float(p)})
    return pd.DataFrame(linhas)


def estatisticas_basicas(serie: pd.Series) -> dict:
    s = serie.dropna()
    if s.empty:
        return {"n": 0}
    return {
        "n": int(s.size),
        "media": float(s.mean()),
        "mediana": float(s.median()),
        "min": float(s.min()),
        "max": float(s.max()),
        "desvio": float(s.std()) if s.size > 1 else float("nan"),
    }
