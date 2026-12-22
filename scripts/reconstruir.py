#!/usr/bin/env python
"""Reconstrói todas as tabelas derivadas a partir dos dados tratados + snapshots
brutos, e calcula saúde das fontes, indicadores e índice experimental.

Uso: python scripts/reconstruir.py
Gera/atualiza em data/tratado/: metricas_regionais, indice_setor_dia,
saude_fontes, incidentes, correlacao_defasagem, boletim_semanal.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import pandas as pd  # noqa: E402

from pulso import analise as an  # noqa: E402
from pulso import armazenamento as arm  # noqa: E402
from pulso import cidades as cid  # noqa: E402
from pulso import incidentes as inc  # noqa: E402
from pulso import indice as ind  # noqa: E402
from pulso import qualidade as q  # noqa: E402
from pulso import resumo  # noqa: E402


def _com_mes(df: pd.DataFrame, coluna_data: str) -> pd.DataFrame:
    d = df.copy()
    d["data"] = pd.to_datetime(d[coluna_data])
    d["mes"] = d["data"].dt.month
    return d


def reconstruir_clima() -> pd.DataFrame:
    """Anomalias de chuva e temperatura por cidade contra a climatologia do
    período disponível (janela curta de ~40 dias: a climatologia é a média por
    mês-do-ano dentro da própria janela — declarado como limitado)."""
    cli = arm.ler_tratado("clima_cidade_dia")
    if cli.empty:
        return pd.DataFrame()
    cli = _com_mes(cli, "data_local")
    partes = []
    for cidade, g in cli.groupby("cidade"):
        g = g.sort_values("data").reset_index(drop=True)
        # chuva_30d só com 30 dias completos (sem min_periods=20: janela parcial não é 30 dias)
        g["chuva_30d"] = g["chuva_mm"].rolling(30, min_periods=30).sum()
        g["chuva_7d"] = g["chuva_mm"].rolling(7, min_periods=7).sum()
        # referência "do período" (não é climatologia histórica): média dentro da janela curta.
        # Colunas renomeadas para deixar explícito que é média da janela (~40 dias).
        ref_chuva = g.groupby("mes")["chuva_mm"].transform("mean")
        ref_tmax = g.groupby("mes")["temp_max_c"].transform("mean")
        ref_tmin = g.groupby("mes")["temp_min_c"].transform("mean")
        g["anomalia_chuva_dia"] = g["chuva_mm"] - ref_chuva
        g["anomalia_temp_max"] = g["temp_max_c"] - ref_tmax
        g["anomalia_temp_min"] = g["temp_min_c"] - ref_tmin
        g["percentil_chuva_dia"] = g["chuva_mm"].rank(pct=True) * 100.0
        g["p95_temp_max"] = g["temp_max_c"].quantile(0.95)
        g["p99_chuva"] = g["chuva_mm"].quantile(0.99)
        g["n_dias_janela"] = len(g)
        partes.append(g)
    out = pd.concat(partes, ignore_index=True)
    arm.salvar_tratado("clima_anomalias_cidade_dia", out,
                       chave=["cidade", "data_local"])
    return out


def reconstruir_metricas_regionais(clima_anom: pd.DataFrame) -> pd.DataFrame:
    """Tabela longa `metricas_regionais`: anomalia e percentil por cidade/mês."""
    if clima_anom.empty:
        return pd.DataFrame()
    linhas = []
    for cidade, g in clima_anom.groupby("cidade"):
        ult = g.sort_values("data").iloc[-1]
        linhas.append({
            "tipo_regiao": "cidade", "codigo_regiao": cidade, "variavel": "chuva_mm",
            "periodo_inicio": g["data"].min().date().isoformat(),
            "periodo_fim": g["data"].max().date().isoformat(),
            "valor": float(ult["chuva_mm"]), "climatologia": float(g["chuva_mm"].mean()),
            "anomalia": float(ult["anomalia_chuva_dia"]),
            "percentil": float(ult["percentil_chuva_dia"]),
            "fonte": "open_meteo",
            "metodologia": "média da janela curta (~40 dias), NÃO climatologia histórica; reanálise ERA5",
        })
        linhas.append({
            "tipo_regiao": "cidade", "codigo_regiao": cidade, "variavel": "temp_max_c",
            "periodo_inicio": g["data"].min().date().isoformat(),
            "periodo_fim": g["data"].max().date().isoformat(),
            "valor": float(ult["temp_max_c"]), "climatologia": float(g["temp_max_c"].mean()),
            "anomalia": float(ult["anomalia_temp_max"]),
            "percentil": float(g["temp_max_c"].rank(pct=True).iloc[-1] * 100),
            "fonte": "open_meteo",
            "metodologia": "média da janela curta (~40 dias), NÃO climatologia histórica; reanálise ERA5",
        })
    out = pd.DataFrame(linhas)
    arm.salvar_tratado("metricas_regionais", out, chave=["codigo_regiao", "variavel"])
    return out


def reconstruir_correlacao() -> pd.DataFrame:
    """Correlação ENSO (RONI) x anomalia de chuva por cidade com defasagem 0–6.

    Limitação: a janela de clima do MVP é curta (~40 dias), então a correlação
    com defasagem é calculada quando houver série mensal suficiente; caso
    contrário marca n insuficiente. Preparado para receber CHIRPS no futuro.
    """
    enso = arm.ler_tratado("enso_indices")
    clima = arm.ler_tratado("clima_cidade_dia")
    if enso.empty or clima.empty:
        return pd.DataFrame()
    r = enso[enso["indice"] == "roni"][["referencia", "valor_c"]].copy()
    r["mes"] = r["referencia"].str[:7]
    c = clima.copy()
    c["mes"] = pd.to_datetime(c["data_local"]).dt.strftime("%Y-%m")
    mensal = c.groupby(["cidade", "mes"], as_index=False)["chuva_mm"].sum()
    linhas = []
    for cidade, g in mensal.groupby("cidade"):
        g = g.rename(columns={"mes": "referencia", "chuva_mm": "anomalia"})
        cor = an.correlacao_defasagem(r, g, max_lag=6)
        cor["cidade"] = cidade
        linhas.append(cor)
    if not linhas:
        return pd.DataFrame()
    out = pd.concat(linhas, ignore_index=True)
    out["n_suficiente"] = out["n"] >= 24
    arm.salvar_tratado("correlacao_defasagem", out, chave=["cidade", "lag"])
    return out


def marcar_fogo_parcial() -> pd.DataFrame:
    """Garante a coluna `parcial` em fogo_dia: um dia igual a hoje (UTC) está em
    andamento no INPE e não pode entrar em rankings nem comparações."""
    fogo = arm.ler_tratado("fogo_dia")
    if fogo.empty:
        return fogo
    hoje = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")
    fogo = fogo.copy()
    fogo["data"] = fogo["data"].astype(str)
    if "parcial" in fogo.columns:
        fogo["parcial"] = fogo["parcial"].astype(bool) | (fogo["data"] == hoje)
    else:
        fogo["parcial"] = fogo["data"] == hoje
    arm.salvar_tratado("fogo_dia", fogo, chave=["data", "estado", "bioma"])
    return fogo


def reconstruir_saude_e_incidentes() -> pd.DataFrame:
    """Calcula `saude_fontes` (4 datas separadas) e registra incidentes técnicos.

    Para cada fonte: `referencia` (último período), `fim_periodo`,
    `publicacao_esperada`, `ultima_coleta_utc` (quando a coleta rodou com sucesso)
    e `atraso_dias` medido desde a PUBLICAÇÃO ESPERADA — não desde o início do
    período. RONI de SON/2026 consultado em 22/12/2026 é SAUDAVEL.
    """
    execu = arm.ler_tratado("execucoes_pipeline")
    agora = pd.Timestamp.now(tz="UTC").to_pydatetime()
    linhas_saude, incidentes = [], []
    enso = arm.ler_tratado("enso_indices")
    ons_ear = arm.ler_tratado("energia_ear_dia")
    fogo = arm.ler_tratado("fogo_dia")
    cli = arm.ler_tratado("clima_cidade_dia")
    chirps = arm.ler_tratado("chuva_mensal_chirps")

    def ultima_ref(df, col, filtro=None, excluir_parcial=False):
        if df.empty:
            return None
        d = df if filtro is None else df[filtro(df)]
        if excluir_parcial and "parcial" in d.columns:
            d = d[~d["parcial"].astype(bool)]
        if d.empty:
            return None
        return str(d[col].max())

    def ultima_coleta(fonte_prefixo: str) -> str | None:
        if execu.empty:
            return None
        ex = execu[execu["fonte"].str.startswith(fonte_prefixo)]
        ex = ex[ex["status"].isin(["SUCESSO", "PARCIAL"])]
        if ex.empty:
            return None
        return str(ex.sort_values("inicio_utc").iloc[-1]["inicio_utc"])

    fontes_obs = [
        ("noaa_roni", ultima_ref(enso, "referencia", lambda d: d["indice"] == "roni"), "noaa"),
        ("noaa_oni", ultima_ref(enso, "referencia", lambda d: d["indice"] == "oni"), "noaa"),
        ("noaa_semanal", ultima_ref(enso, "referencia", lambda d: d["indice"].str.startswith("semanal")), "noaa"),
        ("open_meteo", ultima_ref(cli, "data_local"), "open_meteo"),
        ("ons", ultima_ref(ons_ear, "data"), "ons"),
        ("inpe_queimadas", ultima_ref(fogo, "data", excluir_parcial=True), "inpe"),
        ("chirps_v3", ultima_ref(chirps, "referencia"), "chirps"),
    ]
    for fonte, ref, prefixo in fontes_obs:
        sucesso = True
        if not execu.empty:
            ex = execu[execu["fonte"].str.startswith(prefixo)].sort_values("inicio_utc")
            if not ex.empty:
                sucesso = ex.iloc[-1]["status"] in ("SUCESSO", "PARCIAL")
        coleta = ultima_coleta(prefixo)
        aval = q.avaliar_fonte(fonte, ref, coleta, agora=agora, sucesso_recente=sucesso)
        linhas_saude.append({
            "fonte": fonte, "verificado_em": q.agora_utc(), "referencia": ref,
            "ultima_coleta_valida": ref,  # compatibilidade com a UI antiga (referência)
            "fim_periodo": aval["fim_periodo"], "publicacao_esperada": aval["publicacao_esperada"],
            "ultima_coleta_utc": coleta,
            "cadencia_esperada_dias": aval["cadencia_esperada_dias"],
            "defasagem_publicacao_dias": aval["defasagem_publicacao_dias"],
            "tolerancia_dias": aval["tolerancia_dias"],
            "atraso_dias": aval["atraso_dias"],
            "atraso_exibido_dias": aval.get("atraso_exibido_dias",
                                            max(0.0, aval["atraso_dias"] or 0.0)),
            "estado": aval["estado"],
            "erros_recentes": 0 if sucesso else 1,
            "detalhe": "atraso desde a publicação esperada (fim do período + defasagem)",
        })
        if aval["estado"] == "DEGRADADO" and aval["atraso_dias"] is not None:
            sev = inc.severidade_atraso(fonte, aval["atraso_dias"], aval["cadencia_esperada_dias"])
            incidentes.append({
                "id": f"tecnico:{fonte}:atraso:{ref}", "categoria": "tecnico",
                "tipo": "fonte_atrasada", "escopo": fonte, "severidade": sev,
                "detectado_em": q.agora_utc(), "encerrado_em": None,
                "status": "ABERTO",
                "descricao": f"{fonte} com atraso de {aval['atraso_dias']:.1f} dias desde a publicação esperada",
                "evidencias": {"referencia": ref, "publicacao_esperada": aval["publicacao_esperada"],
                               "estado": aval["estado"]},
            })
    saude = pd.DataFrame(linhas_saude)
    # um registro por fonte (mesmo timestamp/fonte repetido não duplica linha)
    saude = saude.drop_duplicates(subset=["fonte"], keep="last").reset_index(drop=True)
    arm.salvar_tratado("saude_fontes", saude, chave=["fonte"])
    if incidentes:
        arm.salvar_tratado("incidentes", pd.DataFrame(incidentes), chave=["id"])
    return saude


def reconstruir_indice(clima_anom: pd.DataFrame) -> pd.DataFrame:
    """Índice experimental por cidade (chuva_intensa, seca_calor_fogo) e por subsistema (hidroenergia).

    Correções desta rodada:
    - `dias_quentes_p95`: usa `ind.score_dias_quentes` (fração observada ÷ 5% esperado),
      nunca divisão pela própria contagem (que dava 100 com 1 dia acima do p95).
    - `chuva_30d_percentil`: exige 30 dias completos (NaN se a janela não tem 30 dias)
      e só usa percentil quando há histórico de pelo menos 365 dias.
    - Componentes sem base histórica ficam ausentes → setor fica DADOS_INSUFICIENTES
      em vez de mostrar um número sem significado.
    """
    if clima_anom.empty:
        return pd.DataFrame()
    linhas = []
    for cidade, g in clima_anom.groupby("cidade"):
        g = g.sort_values("data").reset_index(drop=True)
        ult = g.iloc[-1]
        n_janela = int(ult.get("n_dias_janela", len(g)))
        # --- setor chuva intensa ---
        p99 = g["p99_chuva"].iloc[-1]
        chuva7 = g["chuva_7d"].iloc[-1]
        chuva_hoje = float(g["chuva_mm"].iloc[-1]) if pd.notna(g["chuva_mm"].iloc[-1]) else None
        score_chuva_dia = None
        if chuva_hoje is not None and pd.notna(p99) and p99 > 0:
            score_chuva_dia = ind.normalizar(min(chuva_hoje, p99), 0, p99, "alta_adversa")
        # chuva_7d: só com 7 dias completos e com histórico suficiente
        score_chuva7 = None
        if pd.notna(chuva7) and n_janela >= ind.HISTORICO_MINIMO_DIAS.get("chuva_30d_percentil", 365):
            score_chuva7 = ind.normalizar(chuva7, g["chuva_7d"].min(), g["chuva_7d"].max(), "alta_adversa")
        res_chuva = ind.calcular("chuva_intensa", {
            "chuva_diaria_p99": {"valor": chuva_hoje, "score": score_chuva_dia,
                                 "motivo": "chuva diária vs p99 da janela (0..p99)"},
            "chuva_7d_percentil": {"valor": None if pd.isna(chuva7) else round(float(chuva7), 1),
                                   "score": score_chuva7,
                                   "motivo": "percentil de chuva 7d (exige 7 dias completos)"},
        })
        # --- setor seca/calor/fogo ---
        chuva30 = ult["chuva_30d"]
        p_chuva30 = None
        if pd.notna(chuva30) and n_janela >= ind.HISTORICO_MINIMO_DIAS.get("chuva_30d_percentil", 365):
            hist30 = g["chuva_30d"].dropna()
            p_chuva30 = an.percentil_historico(chuva30, hist30)
        score_seca = None if p_chuva30 is None else ind.normalizar(p_chuva30, 0, 100, "baixa_adversa")
        # dias quentes: só com histórico >= 365 dias (p95 significativo)
        dias_quentes, score_calor = None, None
        if n_janela >= ind.HISTORICO_MINIMO_DIAS.get("dias_quentes_p95", 365) and pd.notna(ult["p95_temp_max"]):
            p95 = float(ult["p95_temp_max"])
            dias_quentes = int((g["temp_max_c"] > p95).sum())
            score_calor = ind.score_dias_quentes(dias_quentes, n_janela, fracao_esperada=0.05)
        res_seca = ind.calcular("seca_calor_fogo", {
            "chuva_30d_percentil": {"valor": None if p_chuva30 is None else round(p_chuva30, 1),
                                    "score": score_seca,
                                    "motivo": "percentil de chuva 30d (exige 30 dias completos e histórico ≥ 365 d)"},
            "dias_quentes_p95": {"valor": dias_quentes, "score": score_calor,
                                 "motivo": "fração de dias acima do p95 ÷ 5% esperado (histórico ≥ 365 d)"},
            "focos_fogo_relativos": {"valor": None, "score": None,
                                     "motivo": "fogo é por estado; não por cidade"},
        })
        for setor, res in (("chuva_intensa", res_chuva), ("seca_calor_fogo", res_seca)):
            linhas.append({
                "data": ult["data"].date().isoformat(), "escopo": f"cidade:{cidade}",
                "setor": setor, "score": res["score"], "nivel": res["nivel"],
                "componentes": str(res["componentes_usados"]), "motivos": " | ".join(res["motivos"]),
                "cobertura": res["cobertura"], "versao_metodologia": res["versao"],
            })
    # energia: hidroenergia por subsistema
    ear = arm.ler_tratado("energia_ear_dia")
    ena = arm.ler_tratado("energia_ena_dia")
    if not ear.empty:
        for subsis, g in ear.groupby("subsistema"):
            g = g.sort_values("data")
            ult = g.iloc[-1]
            ear_pct = float(ult["ear_percentual"]) if pd.notna(ult["ear_percentual"]) else None
            score_ear = None if ear_pct is None else ind.normalizar(ear_pct, 0, 100, "baixa_adversa")
            ena_pct = None
            if not ena.empty:
                e2 = ena[ena["subsistema"] == subsis].sort_values("data")
                if not e2.empty and pd.notna(e2.iloc[-1]["ena_bruta_pct_mlt"]):
                    ena_pct = float(e2.iloc[-1]["ena_bruta_pct_mlt"])
            score_ena = None if ena_pct is None else ind.normalizar(ena_pct, 0, 200, "baixa_adversa")
            res = ind.calcular("hidroenergia", {
                "ear_percentual_baixo": {"valor": ear_pct, "score": score_ear, "motivo": "EAR %"},
                "ena_pct_mlt_baixo": {"valor": ena_pct, "score": score_ena, "motivo": "ENA % MLT"},
            })
            linhas.append({
                "data": str(ult["data"]), "escopo": f"subsistema:{subsis}", "setor": "hidroenergia",
                "score": res["score"], "nivel": res["nivel"],
                "componentes": str(res["componentes_usados"]), "motivos": " | ".join(res["motivos"]),
                "cobertura": res["cobertura"], "versao_metodologia": res["versao"],
            })
    out = pd.DataFrame(linhas)
    arm.salvar_tratado("indice_setor_dia", out, chave=["data", "escopo", "setor"])
    return out


def reconstruir_spi_e_climatologia() -> pd.DataFrame:
    """SPI-3/6/12 **experimental** por cidade (CHIRPS v3.0 mensal), ajustando a
    Gamma separadamente para cada mês final do acumulado, com amostra mínima por
    mês. + climatologia 1991–2020 por mês do ano + anomalia mensal.
    """
    d = arm.ler_tratado("chuva_mensal_chirps")
    if d.empty:
        return pd.DataFrame()
    partes = []
    for cidade, g in d.groupby("cidade"):
        g = g.sort_values("referencia").reset_index(drop=True)
        s_chuva = g["chuva_mensal_mm"].astype(float)
        meses = g["referencia"].str[5:7].astype(int)
        for escala in (3, 6, 12):
            g[f"spi{escala}"] = an.spi(s_chuva, escala=escala, min_meses=30,
                                       meses_referencia=meses,
                                       min_anos_por_mes=an.SPI_MIN_ANOS_POR_MES).values
        g["mes"] = meses
        g["ano"] = g["referencia"].str[:4].astype(int)
        base = g[(g["ano"] >= 1991) & (g["ano"] <= 2020)]
        if base.empty:
            base = g
        clim = base.groupby("mes")["chuva_mensal_mm"].mean().rename("climatologia_1991_2020")
        g = g.merge(clim, on="mes", how="left")
        g["anomalia_mm"] = g["chuva_mensal_mm"] - g["climatologia_1991_2020"]
        g["anomalia_pct"] = 100.0 * g["anomalia_mm"] / g["climatologia_1991_2020"].replace(0, pd.NA)
        # Climatologia e anomalia do ACUMULADO na própria escala (3/6/12 meses):
        # nunca se extrapola a climatologia mensal para uma janela de 3/6/12 meses.
        # Para cada escala, o acumulado de cada mês final é comparado com a média
        # histórica do MESMO acumulado naquele mês (1991-2020), que é a base temporal
        # correspondente à janela.
        for escala in (3, 6, 12):
            acum = g["chuva_mensal_mm"].astype(float).rolling(escala, min_periods=escala).sum()
            g[f"chuva_{escala}m_mm"] = acum
            clim_esc = (acum[g["ano"].between(1991, 2020)]
                        .groupby(g["mes"][g["ano"].between(1991, 2020)]).mean())
            g[f"climatologia_{escala}m"] = g["mes"].map(clim_esc)
            g[f"anomalia_{escala}m_mm"] = g[f"chuva_{escala}m_mm"] - g[f"climatologia_{escala}m"]
            g[f"spi{escala}_nome"] = "SPI Experimental"
        partes.append(g)
    out = pd.concat(partes, ignore_index=True)
    out["fonte"] = "chirps_v3"
    out["spi_validacao"] = "SPI Experimental: Gamma por mês final do acumulado; não validado contra o CHC"
    arm.salvar_tratado("chuva_mensal_spi", out, chave=["cidade", "referencia"])
    return out


def _roni_publicado_ate(roni: pd.DataFrame, mes_origem: str):
    """Último RONI cuja publicação esperada ocorreu até o fim de `mes_origem`.

    roni: DataFrame com coluna `ref` (YYYY-MM) e `valor_c`.
    Devolve (ref, valor) ou (None, None).
    """
    fim_mes = pd.Timestamp(pd.Period(mes_origem, freq="M").end_time.date(), tz="UTC")
    pub = [q.publicacao_esperada("noaa_roni", r) for r in roni["ref"]]
    ok = roni[[p <= fim_mes for p in pub]]
    if ok.empty:
        return None, None
    u = ok.sort_values("ref").iloc[-1]
    return str(u["ref"]), float(u["valor_c"])


def reconstruir_ml() -> pd.DataFrame:
    """Laboratório ML — backtest rolling-origin SEM vazamento temporal.

    Alvo: anomalia de chuva mensal (mm) de t+1 em relação à climatologia 1991–2020
    (fixa, conhecida antes do período de teste).
    Preditor: RONI de t e de t−1..t−6 (meses já publicados).
    **Disponibilidade real do RONI:** o valor rotulado "2026-08" (mês central da
    sobreposição JJA) só é publicado ~15 dias após o fim do trimestre, ou seja
    em 15/09/2026 — ANTES do alvo de setembro? Não: a previsão para t+1 = 2026-09
    usa o RONI mais recente **publicado até o fim de agosto** (2026-07, MJJ).
    Para cada origem (mês t), o RONI usado é o último cuja publicação esperada
    (`fim_do_período + 15 d`) ocorreu até o último dia do mês t. Isso é uma
    defasagem efetiva de 2 meses sobre o rótulo (lag efetivo ≥ 2), e é aplicado
    a todas as origens — inclusive ao treino.
    Padronização: StandardScaler ajustado SOMENTE no treino de cada origem.
    Baseline: climatologia estimada **só com o treino disponível em cada origem**
    (média expansiva do alvo até a data de corte do fold) — sem olhar o futuro.
    Métrica: MAE e R² no teste (últimos 25% cronológicos).
    """
    import numpy as np
    from sklearn.linear_model import ElasticNet
    from sklearn.metrics import mean_absolute_error, r2_score
    from sklearn.preprocessing import StandardScaler

    chuva = arm.ler_tratado("chuva_mensal_spi")
    enso = arm.ler_tratado("enso_indices")
    if chuva.empty or enso.empty:
        return pd.DataFrame()
    roni = enso[enso["indice"] == "roni"][["referencia", "valor_c"]].copy()
    # mapa: para cada mês de origem t (YYYY-MM), qual RONI já estava publicado no
    # fim do mês t → publicação esperada <= último dia de t.
    roni = roni.copy()
    roni["ref"] = roni["referencia"].astype(str)
    base = chuva[["cidade", "referencia", "anomalia_mm"]].copy()
    base["ref"] = base["referencia"].astype(str)
    base = base.sort_values(["cidade", "ref"]).reset_index(drop=True)
    # RONI "efetivo" disponível em cada mês de origem (rótulo mais recente publicado)
    efetivo = {}
    for ref in sorted(base["ref"].unique()):
        _, valor = _roni_publicado_ate(roni, ref)
        efetivo[ref] = valor
    base["roni_efetivo"] = base["ref"].map(efetivo)
    # features: RONI efetivo no mês de origem e nos 6 meses anteriores (lag 0..6 do efetivo)
    base = base.sort_values(["cidade", "ref"]).reset_index(drop=True)
    for lag in range(0, 7):
        base[f"roni_lag{lag}"] = base.groupby("cidade")["roni_efetivo"].shift(lag)
    base["alvo"] = base.groupby("cidade")["anomalia_mm"].shift(-1)
    feats = [f"roni_lag{l}" for l in range(0, 7)]
    base = base.dropna(subset=feats + ["alvo"])
    linhas = []
    for cidade, g in base.groupby("cidade"):
        g = g.sort_values("ref").reset_index(drop=True)
        n = len(g)
        if n < 120:
            continue
        corte = int(n * 0.75)
        treino = g.iloc[:corte]
        teste = g.iloc[corte:]
        # Baseline climatológico de cada fold: média do alvo SÓ no treino disponível
        # até a origem (média expansiva, nunca olha o futuro). Sem vazamento.
        alvo_treino = g["alvo"].to_numpy(dtype=float)
        pred_base = np.array([alvo_treino[:corte + i].mean() for i in range(len(teste))])
        modelo = ElasticNet(alpha=0.5, l1_ratio=0.2, max_iter=5000)
        scaler = StandardScaler()
        pred_mod = []
        for i in range(len(teste)):
            if i % 12 == 0:
                hist = g.iloc[:corte + i]
                if len(hist) >= 60:
                    X = scaler.fit_transform(hist[feats].to_numpy(dtype=float))
                    modelo.fit(X, hist["alvo"].to_numpy(dtype=float))
            x = scaler.transform(teste[feats].iloc[[i]].to_numpy(dtype=float))
            pred_mod.append(modelo.predict(x)[0])
        pred_mod = np.array(pred_mod)
        y = teste["alvo"].to_numpy(dtype=float)
        mae_base = float(mean_absolute_error(y, pred_base))
        mae_mod = float(mean_absolute_error(y, pred_mod))
        r2_base = float(r2_score(y, pred_base))
        r2_mod = float(r2_score(y, pred_mod))
        venceu = mae_mod < mae_base
        linhas.append({
            "cidade": cidade, "modelo": "elasticnet_roni_disponivel", "baseline": "climatologia_expansiva_treino",
            "n_treino": len(treino), "n_teste": len(teste),
            "mae_baseline": round(mae_base, 2), "mae_modelo": round(mae_mod, 2),
            "r2_baseline": round(r2_base, 3), "r2_modelo": round(r2_mod, 3),
            "venceu_baseline": bool(venceu),
            "status": "venceu_baseline" if venceu else "abaixo_do_baseline",
            "data_avaliacao": q.agora_utc()[:10],
        })
    out = pd.DataFrame(linhas)
    if out.empty:
        return out
    arm.salvar_tratado("modelos_metricas", out, chave=["cidade", "modelo"])
    resumo_ml = pd.DataFrame([{
        "modelo": "elasticnet_roni_disponivel", "baseline": "climatologia_expansiva_treino",
        "cidades": len(out), "venceram": int(out["venceu_baseline"].sum()),
        "mae_medio_baseline": round(out["mae_baseline"].mean(), 2),
        "mae_medio_modelo": round(out["mae_modelo"].mean(), 2),
        "status": "experimento_negativo" if out["venceu_baseline"].mean() <= 0.5 else "experimento_ganho_marginal",
        "ganho_mae_pct": round(100.0 * (out["mae_baseline"].mean() - out["mae_modelo"].mean())
                               / out["mae_baseline"].mean(), 2),
        "data_avaliacao": q.agora_utc()[:10],
    }])
    arm.salvar_tratado("modelos_resumo", resumo_ml, chave=["modelo"])
    return out


def reconstruir_correlacao_longa() -> pd.DataFrame:
    """Correlação ENSO × chuva mensal (CHIRPS, ~30 anos) por cidade, lag 0–6."""
    enso = arm.ler_tratado("enso_indices")
    chuva = arm.ler_tratado("chuva_mensal_spi")
    if enso.empty or chuva.empty:
        return pd.DataFrame()
    r = enso[enso["indice"] == "roni"][["referencia", "valor_c"]].copy()
    linhas = []
    for cidade, g in chuva.groupby("cidade"):
        gg = g[["referencia", "anomalia_mm"]].rename(columns={"anomalia_mm": "anomalia"})
        cor = an.correlacao_defasagem(r, gg, max_lag=6)
        cor["cidade"] = cidade
        linhas.append(cor)
    out = pd.concat(linhas, ignore_index=True)
    out["n_suficiente"] = out["n"] >= 24
    arm.salvar_tratado("correlacao_defasagem_longa", out, chave=["cidade", "lag"])
    return out


def reconstruir_incidentes_ambientais() -> pd.DataFrame:
    """Episódios ambientais observados a partir do SPI-3 (CHIRPS): seca quando
    SPI-3 <= -1.0 (entra) e recupera quando SPI-3 > -0.5 (sai) — histerese.
    Deduplicado por cidade+início. É episódio observado, não desastre confirmado.
    """
    spi = arm.ler_tratado("chuva_mensal_spi")
    if spi.empty:
        return pd.DataFrame()
    linhas = []
    for cidade, g in spi.groupby("cidade"):
        g = g.sort_values("referencia").dropna(subset=["spi3"])
        det = inc.DetectorEpisodio(escopo=cidade, tipo="seca_spi3", entra=-1.0, sai=-0.5,
                                   menor_que=True)
        for _, r in g.iterrows():
            ev = det.atualizar(float(r["spi3"]), str(r["referencia"]))
            if ev and ev["evento"] == "abertura":
                linhas.append({
                    "id": ev["id"], "categoria": "ambiental", "tipo": "seca_spi3",
                    "escopo": cidade, "severidade": "MEDIA" if ev["score"] <= -1.5 else "BAIXA",
                    "detectado_em": ev["quando"], "encerrado_em": None, "status": "ABERTO",
                    "descricao": f"Seca meteorológica (SPI-3 {ev['score']:.2f}) em {cidade}",
                    "evidencias": {"spi3": ev["score"], "fonte": "chirps_v3"},
                })
            elif ev and ev["evento"] == "fechamento":
                for linha in linhas:
                    if linha["id"] == ev["id"]:
                        linha["encerrado_em"] = ev["quando"]
                        linha["status"] = "ENCERRADO"
                        linha["descricao"] += f" — recuperado em {ev['quando']} (SPI-3 {ev['score']:.2f})"
    if not linhas:
        return pd.DataFrame()
    out = pd.DataFrame(linhas).sort_values("detectado_em")
    # últimos 40 episódios (histórico recente) para não inflar
    out = out.tail(40)
    # preserva incidentes TÉCNICOS já registrados (não os descarta)
    antigo = arm.ler_tratado("incidentes")
    if not antigo.empty:
        tecnicos = antigo[antigo["categoria"] == "tecnico"]
        out = pd.concat([tecnicos, out], ignore_index=True)
    out = out.drop_duplicates(subset=["id"], keep="last")
    arm.salvar_tratado("incidentes", out, chave=["id"])
    return out


def reconstruir_boletim(saude: pd.DataFrame) -> str:
    enso = arm.ler_tratado("enso_indices")
    cli = arm.ler_tratado("clima_anomalias_cidade_dia")
    ear = arm.ler_tratado("energia_ear_dia")
    ena = arm.ler_tratado("energia_ena_dia")
    contexto = {"referencia_boletim": q.agora_utc()[:10]}
    if not enso.empty:
        r = enso[enso["indice"] == "roni"].sort_values("referencia")
        o = enso[enso["indice"] == "oni"].sort_values("referencia")
        s = enso[enso["indice"] == "semanal_nino34"].sort_values("referencia")
        episodios = an.episodios_enso(r, indice="roni")
        ult_ref = str(r.iloc[-1]["referencia"])
        episodio_vigente = None
        if not episodios.empty:
            ep = episodios.sort_values("fim").iloc[-1]
            if str(ep["fim"]) == ult_ref:
                episodio_vigente = f"{ep['fase']} ({ep['inicio']}→{ep['fim']}, pico {ep['pico']:+.2f} °C)"
        contexto["enso"] = {
            "roni": float(r.iloc[-1]["valor_c"]), "roni_ref": ult_ref,
            "fase": an.classificar_enso(float(r.iloc[-1]["valor_c"])),
            "episodio_vigente": episodio_vigente,
            "oni": float(o.iloc[-1]["valor_c"]) if not o.empty else None,
            "oni_ref": o.iloc[-1]["referencia"] if not o.empty else None,
            "semanal_nino34": float(s.iloc[-1]["valor_c"]) if not s.empty else None,
            "semanal_ref": s.iloc[-1]["referencia"] if not s.empty else None,
        }
    if not cli.empty:
        brasil = []
        for cidade, g in cli.groupby("cidade"):
            u = g.sort_values("data").iloc[-1]
            brasil.append({
                "cidade": cid.POR_CODIGO[cidade].nome if cidade in cid.POR_CODIGO else cidade,
                "chuva_30d": None if pd.isna(u["chuva_30d"]) else round(float(u["chuva_30d"]), 1),
                "anomalia_chuva": round(float(u["anomalia_chuva_dia"]), 1),
                "temp_max": round(float(u["temp_max_c"]), 1),
                "anomalia_temp": round(float(u["anomalia_temp_max"]), 1),
            })
        contexto["brasil"] = brasil
    if not ear.empty:
        energia = []
        for subsis, g in ear.groupby("subsistema"):
            u = g.sort_values("data").iloc[-1]
            ena_pct = None
            if not ena.empty:
                e2 = ena[ena["subsistema"] == subsis].sort_values("data")
                if not e2.empty:
                    ena_pct = round(float(e2.iloc[-1]["ena_bruta_pct_mlt"]), 1)
            energia.append({"subsistema": subsis,
                            "ear_pct": round(float(u["ear_percentual"]), 1),
                            "ear_mwmes": round(float(u["ear_mwmes"]), 0),
                            "ena_pct_mlt": ena_pct})
        contexto["energia"] = energia
    if not saude.empty:
        contexto["saude"] = saude[["fonte", "estado", "referencia", "fim_periodo",
                                   "publicacao_esperada", "ultima_coleta_utc",
                                   "atraso_dias"]].to_dict("records")
    texto = resumo.gerar_boletim(contexto)
    destino = RAIZ / "data" / "tratado" / "boletim_semanal.md"
    destino.write_text(texto, encoding="utf-8")
    return texto


def main() -> int:
    clima_anom = reconstruir_clima()
    reconstruir_metricas_regionais(clima_anom)
    reconstruir_correlacao()
    reconstruir_spi_e_climatologia()
    reconstruir_correlacao_longa()
    reconstruir_ml()
    marcar_fogo_parcial()
    saude = reconstruir_saude_e_incidentes()
    reconstruir_incidentes_ambientais()
    reconstruir_indice(clima_anom)
    arm.aplicar_retencao()
    reconstruir_boletim(saude)
    print("Reconstrução concluída.")
    print("Tabelas:", sorted(p.stem for p in arm.TRATADO.glob("*.parquet")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
