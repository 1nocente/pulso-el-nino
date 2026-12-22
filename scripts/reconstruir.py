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
        g["chuva_30d"] = g["chuva_mm"].rolling(30, min_periods=20).sum()
        g["chuva_7d"] = g["chuva_mm"].rolling(7, min_periods=5).sum()
        # climatologia mensal dentro da janela
        clim_chuva = g.groupby("mes")["chuva_mm"].transform("mean")
        clim_tmax = g.groupby("mes")["temp_max_c"].transform("mean")
        clim_tmin = g.groupby("mes")["temp_min_c"].transform("mean")
        g["anomalia_chuva_dia"] = g["chuva_mm"] - clim_chuva
        g["anomalia_temp_max"] = g["temp_max_c"] - clim_tmax
        g["anomalia_temp_min"] = g["temp_min_c"] - clim_tmin
        g["percentil_chuva_dia"] = g["chuva_mm"].rank(pct=True) * 100.0
        g["p95_temp_max"] = g["temp_max_c"].quantile(0.95)
        g["p99_chuva"] = g["chuva_mm"].quantile(0.99)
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
            "fonte": "open_meteo", "metodologia": "anomalia vs média mensal da janela (reanálise ERA5)",
        })
        linhas.append({
            "tipo_regiao": "cidade", "codigo_regiao": cidade, "variavel": "temp_max_c",
            "periodo_inicio": g["data"].min().date().isoformat(),
            "periodo_fim": g["data"].max().date().isoformat(),
            "valor": float(ult["temp_max_c"]), "climatologia": float(g["temp_max_c"].mean()),
            "anomalia": float(ult["anomalia_temp_max"]),
            "percentil": float(g["temp_max_c"].rank(pct=True).iloc[-1] * 100),
            "fonte": "open_meteo", "metodologia": "anomalia vs média mensal da janela (reanálise ERA5)",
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


def reconstruir_saude_e_incidentes() -> pd.DataFrame:
    """Calcula `saude_fontes` e registra incidentes técnicos por regra."""
    execu = arm.ler_tratado("execucoes_pipeline")
    agora = pd.Timestamp.now(tz="UTC")
    linhas_saude, incidentes = [], []
    # mapa de última referência válida por fonte a partir das tabelas tratadas
    enso = arm.ler_tratado("enso_indices")
    ons_ear = arm.ler_tratado("energia_ear_dia")
    fogo = arm.ler_tratado("fogo_dia")
    cli = arm.ler_tratado("clima_cidade_dia")

    def ultima_ref(df, col, filtro=None):
        if df.empty:
            return None
        d = df if filtro is None else df[filtro(df)]
        if d.empty:
            return None
        return str(d[col].max())

    fontes_obs = [
        ("noaa_roni", ultima_ref(enso, "referencia", lambda d: d["indice"] == "roni")),
        ("noaa_oni", ultima_ref(enso, "referencia", lambda d: d["indice"] == "oni")),
        ("noaa_semanal", ultima_ref(enso, "referencia", lambda d: d["indice"].str.startswith("semanal"))),
        ("open_meteo", ultima_ref(cli, "data_local")),
        ("ons", ultima_ref(ons_ear, "data")),
        ("inpe_queimadas", ultima_ref(fogo, "data")),
    ]
    for fonte, ref in fontes_obs:
        sucesso = True
        if not execu.empty:
            ex = execu[execu["fonte"].str.startswith(fonte.split("_")[0])].sort_values("inicio_utc")
            if not ex.empty:
                sucesso = ex.iloc[-1]["status"] in ("SUCESSO", "PARCIAL")
        # para fontes de referência mensal, a "última coleta válida" é a data de coleta
        # que produziu o dado mais recente; usamos a referência para frescor de dado.
        if ref is None:
            estado, atraso = ("DESCONHECIDO", None)
        else:
            # refereência mensal (YYYY-MM) -> primeiro dia do mês; semanal -> data
            ref_data = ref if len(ref) == 10 else ref + "-01"
            atraso = q.dias_desde(ref_data, agora.to_pydatetime())
            cad = q.TOLERANCIA_ATRASO.get(fonte, 3)
            estado = "SAUDAVEL" if atraso <= cad else ("ATRASADO" if atraso <= cad * 2 else "DEGRADADO")
            if not sucesso:
                estado = "INDISPONIVEL"
        linhas_saude.append({
            "fonte": fonte, "verificado_em": q.agora_utc(), "ultima_coleta_valida": ref,
            "cadencia_esperada_dias": q.CADENCIA_DIAS.get(fonte, 1),
            "atraso_dias": None if atraso is None else round(atraso, 2),
            "estado": estado, "erros_recentes": 0 if sucesso else 1,
            "detalhe": "calculado por regra de cadência",
        })
        if estado == "DEGRADADO" and atraso is not None:
            sev = inc.severidade_atraso(fonte, atraso, q.CADENCIA_DIAS.get(fonte, 1))
            incidentes.append({
                "id": f"tecnico:{fonte}:atraso:{ref}", "categoria": "tecnico",
                "tipo": "fonte_atrasada", "escopo": fonte, "severidade": sev,
                "detectado_em": q.agora_utc(), "encerrado_em": None,
                "status": "ABERTO", "descricao": f"{fonte} com atraso de {atraso:.1f} dias",
                "evidencias": {"ultima_coleta_valida": ref, "estado": estado},
            })
    saude = pd.DataFrame(linhas_saude)
    arm.salvar_tratado("saude_fontes", saude, chave=["fonte"])
    if incidentes:
        arm.salvar_tratado("incidentes", pd.DataFrame(incidentes), chave=["id"])
    return saude


def reconstruir_indice(clima_anom: pd.DataFrame) -> pd.DataFrame:
    """Índice experimental por cidade: setor `seca_calor_fogo` (chuva 30d e temp)
    e `chuva_intensa` (percentil de chuva diária). Energia (hidro) por subsistema."""
    if clima_anom.empty:
        return pd.DataFrame()
    linhas = []
    for cidade, g in clima_anom.groupby("cidade"):
        g = g.sort_values("data")
        ult = g.iloc[-1]
        # setor chuva intensa: percentil do maior valor de chuva diária nos últimos 7 dias
        p99 = g["p99_chuva"].iloc[-1]
        chuva7 = g["chuva_7d"].iloc[-1]
        score_chuva = ind.normalizar(chuva7, g["chuva_7d"].min(), g["chuva_7d"].max(), "alta_adversa") \
            if pd.notna(chuva7) else None
        chuva_hoje = float(g["chuva_mm"].iloc[-1]) if pd.notna(g["chuva_mm"].iloc[-1]) else None
        score_chuva_dia = None
        if chuva_hoje is not None and pd.notna(p99) and p99 > 0:
            # escopo [0, p99]: 100 = chuva diária >= p99 histórico da janela
            score_chuva_dia = ind.normalizar(min(chuva_hoje, p99), 0, p99, "alta_adversa")
        res_chuva = ind.calcular("chuva_intensa", {
            "chuva_diaria_p99": {"valor": chuva_hoje, "score": score_chuva_dia,
                                 "motivo": "chuva diária vs p99 da janela (0..p99)"},
            "chuva_7d_percentil": {"valor": None if pd.isna(chuva7) else round(float(chuva7), 1),
                                   "score": score_chuva, "motivo": "percentil de chuva 7d"},
        })
        # setor seca/calor: percentil invertido da chuva 30d + dias quentes
        chuva30 = ult["chuva_30d"]
        p_chuva30 = None
        if pd.notna(chuva30):
            hist30 = g["chuva_30d"].dropna()
            p_chuva30 = an.percentil_historico(chuva30, hist30)
        score_seca = None if p_chuva30 is None else ind.normalizar(p_chuva30, 0, 100, "baixa_adversa")
        dias_quentes = int((g["temp_max_c"] > g["p95_temp_max"].iloc[-1]).sum())
        score_calor = ind.normalizar(dias_quentes, 0, max(int((g["temp_max_c"] > g["p95_temp_max"]).sum()), 1), "alta_adversa") \
            if pd.notna(ult["p95_temp_max"]) else None
        res_seca = ind.calcular("seca_calor_fogo", {
            "chuva_30d_percentil": {"valor": None if p_chuva30 is None else round(p_chuva30, 1),
                                    "score": score_seca, "motivo": "percentil de chuva 30d (invertido)"},
            "dias_quentes_p95": {"valor": dias_quentes, "score": score_calor,
                                 "motivo": "dias acima do p95 local"},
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
    """SPI-3/6/12 por cidade (CHIRPS v3.0 mensal) + climatologia 1991–2020 por
    mês do ano + anomalia mensal. Série longa validada (~30 anos)."""
    d = arm.ler_tratado("chuva_mensal_chirps")
    if d.empty:
        return pd.DataFrame()
    partes = []
    for cidade, g in d.groupby("cidade"):
        g = g.sort_values("referencia").reset_index(drop=True)
        s = g["chuva_mensal_mm"].astype(float)
        for escala in (3, 6, 12):
            g[f"spi{escala}"] = an.spi(s, escala=escala, min_meses=30).values
        g["mes"] = g["referencia"].str[5:7].astype(int)
        g["ano"] = g["referencia"].str[:4].astype(int)
        base = g[(g["ano"] >= 1991) & (g["ano"] <= 2020)]
        if base.empty:
            base = g
        clim = base.groupby("mes")["chuva_mensal_mm"].mean().rename("climatologia_1991_2020")
        g = g.merge(clim, on="mes", how="left")
        g["anomalia_mm"] = g["chuva_mensal_mm"] - g["climatologia_1991_2020"]
        g["anomalia_pct"] = 100.0 * g["anomalia_mm"] / g["climatologia_1991_2020"].replace(0, pd.NA)
        partes.append(g)
    out = pd.concat(partes, ignore_index=True)
    out["fonte"] = "chirps_v3"
    arm.salvar_tratado("chuva_mensal_spi", out, chave=["cidade", "referencia"])
    return out


def reconstruir_ml() -> pd.DataFrame:
    """Laboratório ML (Fase 5): backtest cronológico rolling-origin comparando
    baseline (climatologia) com ElasticNet para prever a anomalia de chuva
    mensal por cidade, usando ENSO (RONI/ONI) com defasagens 0–6.

    Regra: o modelo só vira produto se vencer o baseline. Resultado negativo é
    publicado como resultado. Sem vazamento de futuro: previsão de t+1 usa só
    informação até t. Métrica: MAE (mm) e R².
    """
    import numpy as np
    from sklearn.linear_model import ElasticNet
    from sklearn.metrics import mean_absolute_error, r2_score

    chuva = arm.ler_tratado("chuva_mensal_spi")
    enso = arm.ler_tratado("enso_indices")
    if chuva.empty or enso.empty:
        return pd.DataFrame()
    roni = enso[enso["indice"] == "roni"][["referencia", "valor_c"]].rename(
        columns={"valor_c": "roni"})
    oni = enso[enso["indice"] == "oni"][["referencia", "valor_c"]].rename(
        columns={"valor_c": "oni"})
    base = chuva.merge(roni, on="referencia", how="left").merge(oni, on="referencia", how="left")
    base = base.sort_values(["cidade", "referencia"]).reset_index(drop=True)
    for lag in range(0, 7):
        base[f"roni_lag{lag}"] = base.groupby("cidade")["roni"].shift(lag)
    base["alvo"] = base.groupby("cidade")["anomalia_mm"].shift(-1)
    feats = [f"roni_lag{l}" for l in range(0, 7)]
    base = base.dropna(subset=feats + ["alvo"])
    linhas = []
    for cidade, g in base.groupby("cidade"):
        g = g.sort_values("referencia").reset_index(drop=True)
        n = len(g)
        if n < 120:
            continue
        corte_teste = int(n * 0.75)
        treino = g.iloc[:corte_teste]
        teste = g.iloc[corte_teste:]
        # baseline: climatologia = média da anomalia no treino (previsão de anomalia 0)
        pred_base = np.zeros(len(teste))
        pred_mod = []
        # rolling-origin: re-treina a cada bloco de 12 meses com dados até t
        modelo = ElasticNet(alpha=0.5, l1_ratio=0.2, max_iter=5000)
        modelo.fit(treino[feats], treino["alvo"])
        for i in range(len(teste)):
            if i % 12 == 0:
                hist = g.iloc[:corte_teste + i]
                if len(hist) >= 60:
                    modelo.fit(hist[feats], hist["alvo"])
            pred_mod.append(modelo.predict(teste[feats].iloc[[i]])[0])
        pred_mod = np.array(pred_mod)
        y = teste["alvo"].to_numpy()
        mae_base = float(mean_absolute_error(y, pred_base))
        mae_mod = float(mean_absolute_error(y, pred_mod))
        r2_base = float(r2_score(y, pred_base))
        r2_mod = float(r2_score(y, pred_mod))
        venceu = mae_mod < mae_base
        linhas.append({
            "cidade": cidade, "modelo": "elasticnet_roni_lags", "baseline": "climatologia",
            "n_treino": len(treino), "n_teste": len(teste),
            "mae_baseline": round(mae_base, 2), "mae_modelo": round(mae_mod, 2),
            "r2_baseline": round(r2_base, 3), "r2_modelo": round(r2_mod, 3),
            "venceu_baseline": bool(venceu), "status": "venceu_baseline" if venceu else "abaixo_do_baseline",
            "data_avaliacao": q.agora_utc()[:10],
        })
    out = pd.DataFrame(linhas)
    if out.empty:
        return out
    arm.salvar_tratado("modelos_metricas", out, chave=["cidade", "modelo"])
    # resumo agregado (uma linha por modelo)
    resumo_ml = pd.DataFrame([{
        "modelo": "elasticnet_roni_lags", "baseline": "climatologia",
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
        det = inc.DetectorEpisodio(escopo=cidade, tipo="seca_spi3", entra=-1.0, sai=-0.5)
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
        contexto["enso"] = {
            "roni": float(r.iloc[-1]["valor_c"]), "roni_ref": r.iloc[-1]["referencia"],
            "fase": an.classificar_enso(float(r.iloc[-1]["valor_c"])),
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
        contexto["saude"] = saude[["fonte", "estado", "ultima_coleta_valida"]].rename(
            columns={"ultima_coleta_valida": "ultima"}).to_dict("records")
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
    saude = reconstruir_saude_e_incidentes()
    reconstruir_incidentes_ambientais()
    reconstruir_indice(clima_anom)
    reconstruir_boletim(saude)
    print("Reconstrução concluída.")
    print("Tabelas:", sorted(p.stem for p in arm.TRATADO.glob("*.parquet")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
