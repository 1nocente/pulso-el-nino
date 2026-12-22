"""Pulso El Niño — dashboard Streamlit (pt-BR).

Plataforma brasileira de inteligência climática e monitoramento NOC.
Projeto experimental de portfólio. Não é alerta oficial e não substitui os
órgãos competentes (NOAA/CPTEC-INPE/INMET/CEMADEN/Defesa Civil/ONS).

Toda página lê dados reais tratados de data/tratado/*.parquet. Se uma tabela
não existir, a página degrada com aviso — nunca inventa número.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from pulso import analise as an  # noqa: E402
from pulso import armazenamento as arm  # noqa: E402
from pulso import cidades as cid  # noqa: E402
from pulso import indice as ind  # noqa: E402

st.set_page_config(page_title="Pulso El Niño", page_icon="🌊", layout="wide")

COR_FASE = {"EL_NINO": "#d9480f", "LA_NINA": "#1c7ed6", "NEUTRO": "#868e96", "DESCONHECIDO": "#495057"}
COR_ESTADO = {"SAUDAVEL": "#2f9e44", "ATRASADO": "#f08c00", "DEGRADADO": "#e03131",
              "INDISPONIVEL": "#c92a2a", "DESCONHECIDO": "#868e96"}

CSS = """
<style>
.stApp { background: #0b1220; color: #e6edf3; }
h1, h2, h3 { color: #e6edf3; }
[data-testid="stMetric"] { background: #111a2e; border: 1px solid #1f2a44; border-radius: 10px; padding: 12px; }
.aviso { background:#2b1d00; border:1px solid #f08c00; color:#ffd8a8; padding:10px 14px; border-radius:8px; font-size:0.9rem; }
.badge { display:inline-block; padding:2px 8px; border-radius:999px; font-size:0.75rem; font-weight:600; color:#fff; }
.rodape { color:#8b98ad; font-size:0.8rem; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_data(ttl=300, show_spinner=False)
def tabela(nome: str) -> pd.DataFrame:
    return arm.ler_tratado(nome)


def _ler_versao() -> dict:
    return arm.versao_dados()


def aviso():
    st.markdown('<div class="aviso">⚠️ Projeto experimental de portfólio. Não é alerta oficial e não '
                'substitui os órgãos competentes: NOAA/CPC, CPTEC/INPE, INMET, CEMADEN, Defesa Civil e ONS. '
                'Associação não é causalidade. Dados: NOAA, Open-Meteo (reanálise/modelo), ONS e INPE.</div>',
                unsafe_allow_html=True)


def badge(texto: str, cor: str) -> str:
    return f'<span class="badge" style="background:{cor}">{texto}</span>'


def fase_atual():
    enso = tabela("enso_indices")
    if enso.empty:
        return None
    r = enso[enso["indice"] == "roni"].sort_values("referencia")
    if r.empty:
        return None
    ult = r.iloc[-1]
    return {"valor": float(ult["valor_c"]), "ref": str(ult["referencia"]),
            "fase": an.classificar_enso(float(ult["valor_c"]))}


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
st.sidebar.title("🌊 Pulso El Niño")
st.sidebar.caption("Plataforma brasileira de inteligência climática e monitoramento NOC")
paginas = ["Visão geral", "Monitor ENSO", "Monitor Brasil", "Inteligência ambiental",
           "Energia", "Centro de incidentes", "Observabilidade dos dados",
           "Laboratório ML", "Metodologia e fontes"]
pagina = st.sidebar.radio("Navegação", paginas, label_visibility="collapsed")
versao = arm.versao_dados()
st.sidebar.markdown("---")
st.sidebar.caption("Versão dos dados carregados (UTC):")
for nome, meta in list(versao.items())[:6]:
    st.sidebar.caption(f"• {nome}: {meta['atualizado_em_utc']}")
st.sidebar.caption(f"Total de tabelas tratadas: {len(versao)}")

aviso()

# --------------------------------------------------------------------------
# 1. Visão geral / wallboard
# --------------------------------------------------------------------------
if pagina == "Visão geral":
    st.title("Visão geral — Pulso El Niño")
    f = fase_atual()
    c1, c2, c3, c4 = st.columns(4)
    if f:
        c1.metric("RONI vigente", f"{f['valor']:+.2f} °C", f"ref. {f['ref']}")
        c1.markdown(badge(f["fase"], COR_FASE.get(f["fase"], "#495057")), unsafe_allow_html=True)
    else:
        c1.metric("RONI vigente", "n/d")
    cli = tabela("clima_anomalias_cidade_dia")
    if not cli.empty:
        ult = cli.sort_values("data").groupby("cidade").tail(1)
        c2.metric("Cidades-sentinela", f"{ult['cidade'].nunique()}/15", "com dado recente")
        c3.metric("Chuva 30d média", f"{ult['chuva_30d'].mean():.0f} mm", "últimas 15 cidades")
    saude = tabela("saude_fontes")
    if not saude.empty:
        ok = (saude["estado"] == "SAUDAVEL").sum()
        c4.metric("Fontes saudáveis", f"{ok}/{len(saude)}")
    st.markdown("---")
    col_a, col_b = st.columns([2, 1])
    with col_a:
        st.subheader("Fase ENSO vigente (RONI — NOAA/CPC)")
        enso = tabela("enso_indices")
        if not enso.empty:
            r = enso[enso["indice"] == "roni"].sort_values("referencia").tail(120)
            r["data"] = pd.to_datetime(r["referencia"] + "-01")
            fig = go.Figure()
            fig.add_hrect(y0=0.5, y1=r["valor_c"].max() + 0.2, fillcolor="#d9480f", opacity=0.08, line_width=0)
            fig.add_hrect(y0=-0.5, y1=r["valor_c"].min() - 0.2, fillcolor="#1c7ed6", opacity=0.08, line_width=0)
            fig.add_trace(go.Scatter(x=r["data"], y=r["valor_c"], mode="lines+markers",
                                     line=dict(color="#ffd43b", width=2), name="RONI"))
            fig.add_hline(y=0.5, line_dash="dash", line_color="#d9480f")
            fig.add_hline(y=-0.5, line_dash="dash", line_color="#1c7ed6")
            fig.update_layout(template="plotly_dark", height=360, margin=dict(l=10, r=10, t=20, b=10),
                              xaxis_title="Mês de referência", yaxis_title="Anomalia (°C)")
            st.plotly_chart(fig, width="stretch")
            st.caption("Índice mensal; não é métrica ao vivo. Fonte: NOAA/CPC.")
        else:
            st.info("Dados ENSO indisponíveis. Rode a coleta.")
    with col_b:
        st.subheader("Saúde das fontes (NOC)")
        if not saude.empty:
            for _, row in saude.iterrows():
                st.markdown(f"**{row['fonte']}** — " + badge(row["estado"], COR_ESTADO.get(row["estado"], "#495057")),
                            unsafe_allow_html=True)
                st.caption(f"última referência válida: {row['ultima_coleta_valida']} · atraso {row['atraso_dias']} d")
            st.caption("Estados calculados por cadência esperada (fonte mensal não fica indisponível por não "
                       "atualizar ontem). ONS/INPE/open_meteo seguem o calendário de publicação de cada fonte.")
    st.subheader("Resumo do Brasil (última observação por cidade)")
    if not cli.empty:
        ult = cli.sort_values("data").groupby("cidade").tail(1).sort_values("chuva_30d", ascending=False)
        st.dataframe(ult[["cidade", "data", "chuva_30d", "anomalia_chuva_dia", "temp_max_c",
                          "anomalia_temp_max", "percentil_chuva_dia"]].round(1), width="stretch", hide_index=True)

# --------------------------------------------------------------------------
# 2. Monitor ENSO
# --------------------------------------------------------------------------
elif pagina == "Monitor ENSO":
    st.title("Monitor ENSO — Pacífico")
    enso = tabela("enso_indices")
    if enso.empty:
        st.warning("Sem dados ENSO tratados. Rode `python scripts/coletar.py noaa`.")
        st.stop()
    abas = st.tabs(["RONI (principal)", "ONI (comparação)", "Semanal Niño", "Episódios"])
    with abas[0]:
        r = enso[enso["indice"] == "roni"].sort_values("referencia")
        r["data"] = pd.to_datetime(r["referencia"] + "-01")
        fig = px.line(r, x="data", y="valor_c", title="RONI — índice relativo NOAA (1950–presente)")
        fig.add_hline(y=0.5, line_dash="dash", line_color="#d9480f")
        fig.add_hline(y=-0.5, line_dash="dash", line_color="#1c7ed6")
        fig.update_layout(template="plotly_dark", height=420)
        st.plotly_chart(fig, width="stretch")
        st.caption(f"Último valor: {r.iloc[-1]['valor_c']:+.2f} °C em {r.iloc[-1]['referencia']} · "
                   f"fase: {an.classificar_enso(float(r.iloc[-1]['valor_c']))} · Fonte: NOAA/CPC.")
    with abas[1]:
        o = enso[enso["indice"] == "oni"].sort_values("referencia")
        o["data"] = pd.to_datetime(o["referencia"] + "-01")
        fig = px.line(o, x="data", y="valor_c", title="ONI — Oceanic Niño Index (base 30 anos)")
        fig.update_layout(template="plotly_dark", height=420)
        st.plotly_chart(fig, width="stretch")
        st.caption("ONI é complementar histórico; RONI é o índice oficial atual da NOAA.")
    with abas[2]:
        sem = enso[enso["indice"].str.startswith("semanal")].copy()
        sem["regiao"] = sem["indice"].str.replace("semanal_", "")
        sem["data"] = pd.to_datetime(sem["referencia"])
        fig = px.line(sem[sem["data"] >= sem["data"].max() - pd.Timedelta(days=730)],
                      x="data", y="valor_c", color="regiao",
                      title="Anomalia semanal por região Niño (últimos 2 anos)")
        fig.update_layout(template="plotly_dark", height=420)
        st.plotly_chart(fig, width="stretch")
        st.caption("Fonte: NOAA/CPC wksst9120.for. Semana centrada na data indicada.")
    with abas[3]:
        r = enso[enso["indice"] == "roni"]
        ep = an.episodios_enso(r, indice="roni")
        st.dataframe(ep.tail(20).iloc[::-1], width="stretch", hide_index=True)
        st.caption("Regra: ±0,5 °C por 5 sobreposições consecutivas (mesma regra oficial da NOAA). "
                   "RONI aplica limiar relativo. Episódios são classificados com o índice selecionado.")

# --------------------------------------------------------------------------
# 3. Monitor Brasil
# --------------------------------------------------------------------------
elif pagina == "Monitor Brasil":
    st.title("Monitor Brasil — 15 cidades-sentinela")
    st.caption("3 capitais por região geográfica. Capitais não representam a região inteira; "
               "fonte Open-Meteo (reanálise ERA5), não estação oficial.")
    cli = tabela("clima_cidade_dia")
    prev = tabela("previsao_cidade_dia")
    if cli.empty:
        st.warning("Sem dados climáticos tratados. Rode `python scripts/coletar.py open_meteo`.")
        st.stop()
    cli["data"] = pd.to_datetime(cli["data_local"])
    cli["nome"] = cli["cidade"].map(lambda c: cid.POR_CODIGO[c].nome if c in cid.POR_CODIGO else c)
    cli["regiao"] = cli["cidade"].map(lambda c: cid.POR_CODIGO[c].regiao if c in cid.POR_CODIGO else "")
    # acrescenta agregados/anomalias já calculados em reconstruir.py (join por cidade+data)
    anom = tabela("clima_anomalias_cidade_dia")
    if not anom.empty:
        anom["data"] = pd.to_datetime(anom["data"])
        cols = ["cidade", "data", "chuva_30d", "chuva_7d", "anomalia_chuva_dia",
                "anomalia_temp_max", "percentil_chuva_dia"]
        cols = [c for c in cols if c in anom.columns]
        cli = cli.merge(anom[cols], on=["cidade", "data"], how="left", suffixes=("", "_a"))
    for col in ["chuva_30d", "anomalia_chuva_dia", "anomalia_temp_max", "percentil_chuva_dia"]:
        if col not in cli.columns:
            cli[col] = float("nan")
    regioes = ["Todas"] + sorted(cli["regiao"].unique().tolist())
    reg = st.selectbox("Região", regioes)
    filtrado = cli if reg == "Todas" else cli[cli["regiao"] == reg]
    cidades = sorted(filtrado["nome"].unique().tolist())
    cid_sel = st.selectbox("Cidade", ["Todas"] + cidades)
    if cid_sel != "Todas":
        filtrado = filtrado[filtrado["nome"] == cid_sel]
    ult = filtrado.sort_values("data").groupby("nome").tail(1)
    # mapa: junta lat/lon das cidades-sentinela (coordenadas validadas)
    coords = pd.DataFrame([c.as_dict() for c in cid.CIDADES_SENTINELA])[["codigo", "latitude", "longitude"]]
    ult = ult.merge(coords, left_on="cidade", right_on="codigo", how="left")
    fig = px.scatter_map(ult, lat="latitude", lon="longitude", hover_name="nome",
                         color="chuva_mm", size="chuva_30d" if "chuva_30d" in ult else "chuva_mm",
                         color_continuous_scale="Blues", zoom=3, height=520,
                         map_style="carto-darkmatter",
                         title="Cidades-sentinela — chuva diária recente (mm)")
    fig.update_layout(template="plotly_dark", margin=dict(l=0, r=0, t=40, b=0))
    st.plotly_chart(fig, width="stretch")
    st.subheader("Série diária")
    if cid_sel != "Todas":
        s = filtrado.sort_values("data")
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(x=s["data"], y=s["chuva_mm"], name="Chuva (mm)", marker_color="#4dabf7"))
        fig2.add_trace(go.Scatter(x=s["data"], y=s["temp_max_c"], name="Tmax (°C)", yaxis="y2", line=dict(color="#ff922b")))
        fig2.update_layout(template="plotly_dark", height=380, yaxis=dict(title="Chuva (mm)"),
                           yaxis2=dict(title="Tmax (°C)", overlaying="y", side="right"))
        st.plotly_chart(fig2, width="stretch")
    else:
        st.info("Selecione uma cidade para ver a série diária.")
    st.subheader("Última observação por cidade")
    st.dataframe(ult[["nome", "data", "chuva_mm", "chuva_30d", "temp_max_c", "temp_min_c",
                      "anomalia_chuva_dia", "anomalia_temp_max", "percentil_chuva_dia"]].round(1),
                 width="stretch", hide_index=True)
    st.caption("Dia climático no fuso local da cidade. Ausente ≠ zero.")
    if not prev.empty:
        st.subheader("Previsão (Open-Meteo Forecast — modelo, não observação)")
        p = prev.copy()
        p["nome"] = p["cidade"].map(lambda c: cid.POR_CODIGO[c].nome if c in cid.POR_CODIGO else c)
        if cid_sel != "Todas":
            p = p[p["nome"] == cid_sel]
        p = p.sort_values(["nome", "valido_para"]).head(60)
        st.dataframe(p[["nome", "emitido_em", "valido_para", "horizonte_dias",
                        "chuva_prevista_mm", "temp_max_prevista_c"]], width="stretch", hide_index=True)
        st.caption("Previsão é emitida por modelo; rotulada como previsão, nunca como observação.")

# --------------------------------------------------------------------------
# 4. Inteligência ambiental
# --------------------------------------------------------------------------
elif pagina == "Inteligência ambiental":
    st.title("Inteligência ambiental")
    st.caption("Anomalias, percentis e índice experimental. Metodologia em docs/metodologia.md.")
    cli = tabela("clima_anomalias_cidade_dia")
    if cli.empty:
        st.warning("Sem dados de anomalias. Rode `python scripts/reconstruir.py`.")
        st.stop()
    cli["nome"] = cli["cidade"].map(lambda c: cid.POR_CODIGO[c].nome if c in cid.POR_CODIGO else c)
    st.subheader("Anomalia de temperatura máxima (última observação)")
    ult = cli.sort_values("data").groupby("nome").tail(1).sort_values("anomalia_temp_max")
    fig = px.bar(ult, x="anomalia_temp_max", y="nome", orientation="h",
                 color="anomalia_temp_max", color_continuous_scale="RdYlBu_r",
                 title="Anomalia da temp. máxima vs média do mês (janela ERA5)")
    fig.update_layout(template="plotly_dark", height=460)
    st.plotly_chart(fig, width="stretch")
    st.subheader("Percentil de chuva diária (última observação)")
    fig2 = px.bar(ult.sort_values("percentil_chuva_dia"), x="percentil_chuva_dia", y="nome",
                  orientation="h", color="percentil_chuva_dia", color_continuous_scale="Blues",
                  title="Percentil empírico da chuva do dia dentro da janela")
    fig2.update_layout(template="plotly_dark", height=460)
    st.plotly_chart(fig2, width="stretch")
    st.caption("Janela curta (~40 dias): climatologia e percentis são limitados e declarados. "
               "SPI-3/6/12 e CHIRPS são fase posterior (série longa validada).")
    st.subheader("Índice experimental por setor")
    idx = tabela("indice_setor_dia")
    if idx.empty:
        st.info("Índice experimental ainda não calculado.")
    else:
        setor = st.selectbox("Setor", sorted(idx["setor"].unique().tolist()))
        d = idx[idx["setor"] == setor].sort_values("score", ascending=False)
        st.dataframe(d[["escopo", "data", "score", "nivel", "cobertura", "versao_metodologia"]],
                     width="stretch", hide_index=True)
        st.caption("Faixas heurísticas (0–25 BAIXO, 25–50 MODERADO, 50–75 ELEVADO, 75–100 MUITO ELEVADO). "
                   "Não é probabilidade de enchente, incêndio ou apagão. Só é calculado com cobertura ≥ 80% "
                   "e componentes essenciais presentes; senão 'dados insuficientes'.")

# --------------------------------------------------------------------------
# 5. Energia
# --------------------------------------------------------------------------
elif pagina == "Energia":
    st.title("Energia — EAR/ENA por subsistema (ONS)")
    st.caption("Fonte: ONS Dados Abertos (CC-BY). Subsistemas NE, N, SE, S do SIN. "
               "EAR/ENA não medem apagão e não devem ser copiadas para regiões do IBGE.")
    ear = tabela("energia_ear_dia")
    ena = tabela("energia_ena_dia")
    if ear.empty:
        st.warning("Sem dados de energia. Rode `python scripts/coletar.py ons`.")
        st.stop()
    ear["data"] = pd.to_datetime(ear["data"])
    fig = px.line(ear.sort_values("data"), x="data", y="ear_percentual", color="subsistema",
                  title="Energia Armazenada (EAR) — % por subsistema")
    fig.update_layout(template="plotly_dark", height=420)
    st.plotly_chart(fig, width="stretch")
    if not ena.empty:
        ena["data"] = pd.to_datetime(ena["data"])
        fig2 = px.line(ena.sort_values("data"), x="data", y="ena_bruta_pct_mlt", color="subsistema",
                       title="Energia Natural Afluente (ENA) — % da MLT")
        fig2.update_layout(template="plotly_dark", height=420)
        st.plotly_chart(fig2, width="stretch")
    st.subheader("Última observação por subsistema")
    ult = ear.sort_values("data").groupby("subsistema").tail(1)
    st.dataframe(ult[["subsistema", "subsistema_nome", "data", "ear_percentual", "ear_mwmes", "ear_max_mwmes"]].round(1),
                 width="stretch", hide_index=True)
    st.caption("EAR = energia armazenada; ENA = energia natural afluente. Não são probabilidade de apagão.")

# --------------------------------------------------------------------------
# 6. Centro de incidentes
# --------------------------------------------------------------------------
elif pagina == "Centro de incidentes":
    st.title("Centro de incidentes")
    st.caption("Incidentes técnicos (infraestrutura de dados) separados de observações ambientais. "
               "Incidente ambiental é episódio observado, não desastre confirmado.")
    incd = tabela("incidentes")
    if incd.empty:
        st.success("Nenhum incidente aberto no período.")
    else:
        cat = st.radio("Categoria", ["Todos", "tecnico", "ambiental"], horizontal=True)
        d = incd if cat == "Todos" else incd[incd["categoria"] == cat]
        st.dataframe(d[["id", "categoria", "tipo", "escopo", "severidade", "status",
                        "detectado_em", "descricao"]], width="stretch", hide_index=True)
        st.caption("Severidades: INFO, BAIXA, MEDIA, ALTA, CRITICA. Definições em docs/operacao.md.")
    st.subheader("Incidentes ambientais observados (seca — SPI-3, CHIRPS)")
    amb = incd[incd["categoria"] == "ambiental"] if not incd.empty else pd.DataFrame()
    if amb.empty:
        st.info("Nenhum episódio de seca (SPI-3 ≤ −1) registrado no histórico recente.")
    else:
        st.dataframe(amb[["id", "tipo", "escopo", "severidade", "status", "detectado_em",
                          "encerrado_em", "descricao"]], use_container_width=True, hide_index=True)
        st.caption("Histerese: entra com SPI-3 ≤ −1,0 e recupera com SPI-3 > −0,5. Episódio "
                   "observado, não desastre confirmado. Fonte: CHIRPS v3.0.")
    st.subheader("Incidentes ambientais observados (fogo)")
    fogo = tabela("fogo_dia")
    if not fogo.empty:
        d = fogo.sort_values("focos", ascending=False).head(10)
        st.dataframe(d[["data", "estado", "bioma", "focos", "satelites_referencia"]],
                     width="stretch", hide_index=True)
        st.caption("Foco de calor = pixel quente de satélite (INPE). Não é incêndio confirmado nem área queimada.")

# --------------------------------------------------------------------------
# 7. Observabilidade dos dados
# --------------------------------------------------------------------------
elif pagina == "Observabilidade dos dados":
    st.title("Observabilidade dos dados (NOC)")
    saude = tabela("saude_fontes")
    if saude.empty:
        st.warning("Sem dados de saúde. Rode `python scripts/reconstruir.py`.")
        st.stop()
    for _, row in saude.iterrows():
        c = st.columns([2, 1, 1, 1, 1])
        c[0].markdown(f"**{row['fonte']}**")
        c[1].markdown(badge(row["estado"], COR_ESTADO.get(row["estado"], "#495057")), unsafe_allow_html=True)
        c[2].caption(f"última válida: {row['ultima_coleta_valida']}")
        c[3].caption(f"atraso: {row['atraso_dias']} d")
        c[4].caption(f"cadência: {row['cadencia_esperada_dias']} d")
    st.subheader("Execuções do pipeline")
    ex = tabela("execucoes_pipeline")
    if not ex.empty:
        st.dataframe(ex.sort_values("inicio_utc", ascending=False).head(50),
                     width="stretch", hide_index=True)
    st.caption("Cada execução do GitHub Actions é persistida porque o runner é efêmero. "
               "Cron não é SLA. Estados calculados por cadência esperada de cada fonte.")

# --------------------------------------------------------------------------
# 8. Laboratório ML
# --------------------------------------------------------------------------
elif pagina == "Laboratório ML":
    st.title("Laboratório ML — experimentos avaliados")
    st.caption("Baseline primeiro. Modelo só entra se vencer baseline em backtest cronológico. "
               "Resultado negativo é publicado como resultado.")
    cor = tabela("correlacao_defasagem_longa")
    if cor.empty:
        cor = tabela("correlacao_defasagem")
    if cor.empty:
        st.info("Sem tabela de correlação. Requer série mensal suficiente (CHIRPS ou arquivo longo).")
    else:
        cid_ok = cor[cor["n_suficiente"] == True]["cidade"].unique().tolist()  # noqa: E712
        if cid_ok:
            sel = st.selectbox("Cidade", cid_ok)
            d = cor[cor["cidade"] == sel].sort_values("lag")
            st.dataframe(d[["lag", "r", "n", "p"]].round(3), width="stretch", hide_index=True)
            st.caption("Correlação de Pearson com remoção da média mensal (sazonalidade). "
                       "Exploração; não é causalidade. Defasagem em meses (ENSO em t × clima em t+lag).")
        else:
            st.info("Nenhuma cidade com série mensal suficiente (n≥24) para correlação com defasagem. "
                    "A janela de clima do MVP é curta (~40 dias); a correlação robusta entra com a série longa (CHIRPS).")
    st.subheader("Modelos e métricas (backtest cronológico)")
    resumo_ml = tabela("modelos_resumo")
    met = tabela("modelos_metricas")
    if resumo_ml.empty or met.empty:
        st.info("Nenhum modelo avaliado ainda. Rode `python scripts/reconstruir.py` após a coleta CHIRPS.")
    else:
        r0 = resumo_ml.iloc[0]
        c = st.columns(4)
        c[0].metric("Modelo", str(r0["modelo"]))
        c[1].metric("Baseline", str(r0["baseline"]))
        c[2].metric("MAE médio (baseline)", f"{r0['mae_medio_baseline']:.1f} mm")
        c[3].metric("MAE médio (modelo)", f"{r0['mae_medio_modelo']:.1f} mm")
        st.caption(f"Cidades que venceram o baseline: {r0['venceram']}/{r0['cidades']} · "
                   f"ganho médio de MAE: {r0.get('ganho_mae_pct', 0):+.1f}% · "
                   f"status: {r0['status']} · avaliado em {r0['data_avaliacao']}")
        st.dataframe(met[["cidade", "n_treino", "n_teste", "mae_baseline", "mae_modelo",
                          "r2_baseline", "r2_modelo", "venceu_baseline", "status"]],
                     use_container_width=True, hide_index=True)
        st.caption("Ganho médio pequeno (MAE ~1%). O modelo é **experimento**: só vira produto se vencer o "
                   "baseline em backtest rolling-origin com margem clara. Resultado negativo é publicado. "
                   "Previsão de t+1 usa apenas informação até t (sem vazamento de futuro).")
    st.subheader("SPI-3/6/12 e anomalia mensal (CHIRPS v3.0, 1997–2026)")
    spi = tabela("chuva_mensal_spi")
    if spi.empty:
        st.info("Sem série longa CHIRPS. Rode `python scripts/coletar.py chirps`.")
    else:
        cid_spi = st.selectbox("Cidade (SPI)", sorted(spi["cidade"].unique().tolist()), key="spi_cid")
        dspi = spi[spi["cidade"] == cid_spi].sort_values("referencia")
        fig = go.Figure()
        for col, nome in (("spi3", "SPI-3"), ("spi6", "SPI-6"), ("spi12", "SPI-12")):
            if col in dspi.columns:
                fig.add_trace(go.Scatter(x=dspi["referencia"], y=dspi[col], name=nome))
        fig.add_hline(y=0, line_color="#868e96")
        fig.add_hline(y=-1, line_dash="dash", line_color="#d9480f")
        fig.update_layout(template="plotly_dark", height=380, title="SPI — seca meteorológica (Gamma, Normal(0,1))")
        st.plotly_chart(fig, use_container_width=True)
        u = dspi.iloc[-1]
        st.caption(f"Último mês {u['referencia']}: chuva {u['chuva_mensal_mm']:.1f} mm · "
                   f"anomalia {u['anomalia_mm']:+.1f} mm ({u['anomalia_pct']:+.0f}% vs 1991–2020) · "
                   f"SPI-3 {u['spi3']:+.2f} · SPI-6 {u['spi6']:+.2f} · SPI-12 {u['spi12']:+.2f}. "
                   "SPI < −1 indica seca moderada; é implementação didática (validar contra o CHC).")
        st.dataframe(dspi.tail(12)[["referencia", "chuva_mensal_mm", "climatologia_1991_2020",
                                     "anomalia_mm", "spi3", "spi6", "spi12"]].round(1),
                     use_container_width=True, hide_index=True)

# --------------------------------------------------------------------------
# 9. Metodologia e fontes
# --------------------------------------------------------------------------
elif pagina == "Metodologia e fontes":
    st.title("Metodologia e fontes")
    st.markdown("""
**Pulso El Niño** é um observatório público e experimental. Cada número tem fonte, data,
método e estado de saúde da coleta.

### Fontes (ver docs/fontes.md para o registro completo)
| Fonte | Uso | Tipo de dado | Licença |
|---|---|---|---|
| NOAA/CPC | RONI, ONI, semanal Niño | índice oficial | domínio público |
| Open-Meteo | chuva/temperatura (15 cidades) | reanálise ERA5 + modelo | CC BY 4.0 |
| ONS Dados Abertos | EAR/ENA por subsistema | observação operacional | CC-BY |
| INPE Queimadas | focos de calor | satélite (pixel quente) | atribuição INPE |

### Métodos
- **Classificação ENSO:** limiar ±0,5 °C por 5 sobreposições consecutivas (regra NOAA).
- **Anomalia:** valor − climatologia do mês do ano (sazonalidade sempre considerada).
- **Z robusto:** (x − mediana) / (1,4826 × MAD); MAD zero → não calculado.
- **Percentil histórico:** empírico, local, por estação do ano.
- **SPI-3/6/12:** só com série longa validada (CHIRPS) — fase posterior.
- **Índice experimental:** média ponderada de componentes normalizados 0–100, cobertura ≥ 80%
  e essenciais presentes; senão "dados insuficientes". Faixas heurísticas, não oficiais.
- **Correlação com defasagem:** Pearson com remoção da média mensal; exploração, não causalidade.

### Limites
- Projeto experimental de portfólio. **Não é alerta oficial.**
- Correlação não demonstra causalidade.
- EAR/ENA não medem apagão. Foco de calor não é incêndio confirmado.
- Cidades-sentinela não representam a região inteira.
- Dados da NOAA são revisáveis; revisões são preservadas no bruto (hash + manifesto).
- Sistema funciona sem LLM e sem chave.
""")
    st.caption("Órgãos oficiais: NOAA/CPC · CPTEC/INPE · INMET · CEMADEN · Defesa Civil · ONS")
