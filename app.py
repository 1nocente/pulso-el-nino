"""Pulso El Niño — dashboard Streamlit (pt-BR).

Plataforma brasileira de inteligência climática e monitoramento NOC.
Projeto experimental de portfólio. Não é alerta oficial e não substitui os
órgãos competentes (NOAA/CPTEC-INPE/INMET/CEMADEN/Defesa Civil/ONS).

Toda página lê dados reais tratados de data/tratado/*.parquet. Se uma tabela
não existir, a página degrada com aviso — nunca inventa número.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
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
from pulso import qualidade as q  # noqa: E402
from pulso import ui_tema as ui  # noqa: E402
from pulso.fontes import inmet  # noqa: E402

st.set_page_config(page_title="Pulso El Niño", page_icon="🌊", layout="wide")

# Paleta única (mesma em todas as páginas, na sidebar e nos gráficos) — vem do
# sistema visual em src/pulso/ui_tema.py, derivado do banner.
COR_FASE = ui.COR_FASE
COR_ESTADO = ui.COR_ESTADO
COR_RISCO = ui.COR_RISCO


def cor_risco(nivel: str) -> str:
    return COR_RISCO.get(str(nivel).upper(), "#495057")


def badge_risco(nivel: str) -> str:
    return badge(str(nivel).replace("_", " "), cor_risco(nivel))

st.markdown(ui.css(), unsafe_allow_html=True)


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


COR_FRESCOR = ui.COR_FRESCOR

# Tolerância (min) e tempo de rede (s) da busca ao vivo da página "Brasil agora".
TOLERANCIA_AO_VIVO = {"open_meteo_current": 15, "inmet_avisos": 5}
TIMEOUT_REDE_S = 5.0


def badge_frescor(estado: str) -> str:
    return badge(estado.replace("_", " "), COR_FRESCOR.get(estado, "#868e96"))


def fmt_brasilia(iso_utc: str | None) -> str:
    """ISO UTC -> 'dd/mm HH:MM (BRT)'. Sem dado -> 'n/d'."""
    if not iso_utc:
        return "n/d"
    try:
        t = pd.Timestamp(str(iso_utc))
        if t.tzinfo is None:
            t = t.tz_localize("UTC")
        return t.tz_convert("America/Sao_Paulo").strftime("%d/%m %H:%M (BRT)")
    except (ValueError, TypeError):
        return str(iso_utc)


def _http_get(url: str, timeout: float = TIMEOUT_REDE_S) -> bytes:
    """GET curto com biblioteca padrão (urllib). Erro de rede/timeout sobe."""
    req = urllib.request.Request(url, headers={"User-Agent": "PulsoElNino/0.1 (portfólio)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _agora_iso() -> str:
    return pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


@st.cache_data(ttl=120, show_spinner=False)
def _busca_open_meteo_current() -> tuple[list[dict], str]:
    """Consulta ao vivo o bloco `current` do Open-Meteo para as 15 cidades."""
    linhas = []
    for c in cid.CIDADES_SENTINELA:
        url = (f"https://api.open-meteo.com/v1/forecast?latitude={c.latitude}"
               f"&longitude={c.longitude}&current=temperature_2m,relative_humidity_2m,"
               f"apparent_temperature,precipitation,weather_code&timezone={c.fuso}")
        d = json.loads(_http_get(url).decode("utf-8"))
        cur = d.get("current") or {}
        if cur.get("time") is None:
            raise ValueError("resposta sem bloco current")
        t = pd.Timestamp(cur["time"])
        if t.tzinfo is None:
            t = t.tz_localize(d.get("timezone") or "UTC")
        linhas.append({
            "cidade": c.codigo, "nome": c.nome, "uf": c.uf, "regiao": c.regiao,
            "emitido_em_utc": t.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "temperatura_c": cur.get("temperature_2m"),
            "sensacao_c": cur.get("apparent_temperature"),
            "umidade_pct": cur.get("relative_humidity_2m"),
            "precipitacao_mm": cur.get("precipitation"),
            "weather_code": cur.get("weather_code"),
            "weather_texto": "",
            "coletado_em_utc": _agora_iso(),
            "lat_modelo": d.get("latitude"), "lon_modelo": d.get("longitude"),
        })
    return linhas, _agora_iso()


@st.cache_data(ttl=120, show_spinner=False)
def _busca_inmet_rss() -> tuple[list[dict], str]:
    """Consulta ao vivo o feed RSS de avisos do INMET e devolve os itens crus."""
    from pulso.fontes import inmet as _inmet  # parser local (stdlib, sem rede)
    conteudo = _http_get(_inmet.URL_RSS)
    return _inmet.parsear_rss(conteudo, _agora_iso()), _agora_iso()


def _rotulo_frescor(meta: dict) -> tuple[str, str]:
    """(texto do badge, chave de cor) a partir do meta de origem."""
    minutos = meta.get("minutos")
    tol = meta.get("tolerancia_min", 15)
    if meta["origem"] == "ao_vivo":
        # a função é cacheada 120 s: chamada recente = AO VIVO; reuso do cache = CACHE
        idade = meta.get("idade_cache_s")
        if idade is not None and idade > 1:
            return f"CACHE ({idade / 60:.0f} min)", "CACHE"
        return "AO VIVO", "AO_VIVO"
    if minutos is None:
        return "FALLBACK (sem leitura)", "FALLBACK"
    if minutos < tol:
        return "AO VIVO", "AO_VIVO"
    hora = fmt_brasilia(meta.get("coletado_em_utc")).replace(" (BRT)", "")
    return f"FALLBACK (última leitura: {hora} - {minutos:.0f} min atrás)", "FALLBACK"


def _texto_atraso(row) -> str:
    """Atraso nunca é exibido negativo: <= 0 vira '0 d · em dia' com a próxima publicação."""
    try:
        if "atraso_exibido_dias" in row and row.get("atraso_exibido_dias") is not None:
            atraso = float(row["atraso_exibido_dias"])
        else:
            atraso = float(row.get("atraso_dias"))
    except (TypeError, ValueError):
        return "atraso: n/d"
    if atraso <= 0:
        pub = row.get("publicacao_esperada")
        try:
            pub_txt = pd.Timestamp(pub).strftime("%d/%m/%Y")
        except (ValueError, TypeError):
            pub_txt = "n/d"
        return f"0 d · Em dia (próxima publicação esperada em {pub_txt})"
    return f"atraso: {atraso:.1f} d"


def _idade_cache_s(coletado_em_utc: str | None) -> float | None:
    """Segundos desde a coleta que está no cache (None se não houver)."""
    if not coletado_em_utc:
        return None
    try:
        t = pd.Timestamp(coletado_em_utc)
        if t.tzinfo is None:
            t = t.tz_localize("UTC")
        return max(0.0, (pd.Timestamp.now(tz="UTC") - t).total_seconds())
    except (ValueError, TypeError):
        return None


def tempo_agora() -> tuple[pd.DataFrame, dict]:
    """Tempo presente: busca ao vivo (Open-Meteo `current`), fallback no Parquet.

    Devolve (df, meta) com meta["origem"] em {"ao_vivo", "cache", "fallback"}.
    `cache` = a busca ao vivo está no cache de 2 min (dentro da tolerância);
    `fallback` = a chamada falhou e usamos o Parquet local (dado antigo, rotulado).
    """
    agora_ts = pd.Timestamp.now(tz="UTC").to_pydatetime()
    try:
        linhas, coletado = _busca_open_meteo_current()
        df = pd.DataFrame(linhas)
        df["weather_texto"] = df["weather_code"].map(
            lambda c: _texto_wmo(c))
        minutos = 0.0
        origem = "ao_vivo"
    except Exception as e:  # noqa: BLE001 — rede/timeout/JSON inválido
        df = arm.ler_tratado("clima_agora_cidade")
        coletado = df["coletado_em_utc"].max() if not df.empty else None
        minutos = (None if not coletado else
                   max(0.0, (agora_ts - pd.Timestamp(coletado).to_pydatetime()).total_seconds() / 60.0))
        origem = "fallback"
        meta_erro = f"{type(e).__name__}: {str(e)[:120]}"
        return df, {"origem": origem, "coletado_em_utc": coletado, "minutos": minutos,
                    "erro": meta_erro, "tolerancia_min": TOLERANCIA_AO_VIVO["open_meteo_current"]}
    return df, {"origem": origem, "coletado_em_utc": coletado, "minutos": minutos,
                "erro": None, "tolerancia_min": TOLERANCIA_AO_VIVO["open_meteo_current"]}


def _texto_wmo(code) -> str:
    from pulso.fontes.open_meteo import texto_tempo
    return texto_tempo(code)


def avisos_inmet() -> tuple[pd.DataFrame, dict]:
    """Avisos do INMET: busca ao vivo (RSS), fallback no Parquet local."""
    agora_ts = pd.Timestamp.now(tz="UTC").to_pydatetime()
    try:
        itens, coletado = _busca_inmet_rss()
        df = pd.DataFrame(itens) if itens else pd.DataFrame(
            columns=["id", "titulo", "evento", "severidade", "status_fonte", "inicio_utc",
                     "fim_utc", "descricao", "areas", "link", "link_grafico", "pub_date",
                     "coletado_em_utc"])
        return df, {"origem": "ao_vivo", "coletado_em_utc": coletado, "minutos": 0.0,
                    "erro": None, "tolerancia_min": TOLERANCIA_AO_VIVO["inmet_avisos"]}
    except Exception as e:  # noqa: BLE001
        df = arm.ler_tratado("inmet_avisos")
        coletado = df["coletado_em_utc"].max() if not df.empty else None
        minutos = (None if not coletado else
                   max(0.0, (agora_ts - pd.Timestamp(coletado).to_pydatetime()).total_seconds() / 60.0))
        return df, {"origem": "fallback", "coletado_em_utc": coletado, "minutos": minutos,
                    "erro": f"{type(e).__name__}: {str(e)[:120]}",
                    "tolerancia_min": TOLERANCIA_AO_VIVO["inmet_avisos"]}


def fase_atual():
    enso = tabela("enso_indices")
    if enso.empty:
        return None
    r = enso[enso["indice"] == "roni"].sort_values("referencia")
    if r.empty:
        return None
    ult = r.iloc[-1]
    episodios = an.episodios_enso(r, indice="roni")
    vigente = None
    if not episodios.empty:
        ep = episodios.sort_values("fim").iloc[-1]
        if str(ep["fim"]) == str(ult["referencia"]):
            vigente = ep
    return {"valor": float(ult["valor_c"]), "ref": str(ult["referencia"]),
            "fase": an.classificar_enso(float(ult["valor_c"])),
            "episodio": vigente}


def _cli_ultimo():
    """Última observação por cidade na janela curta (~40 dias) + agregados."""
    cli = tabela("clima_anomalias_cidade_dia")
    if cli.empty:
        return cli
    return cli.sort_values("data").groupby("cidade").tail(1)


def _saude_fontes():
    saude = tabela("saude_fontes")
    if saude.empty:
        return saude
    return saude.drop_duplicates(subset=["fonte"], keep="last")


def texto_fase(f) -> str:
    """Deixa explícito: episódio confirmado pela regra de 5 sobreposições ou
    apenas o limiar atingido no último RONI."""
    if not f:
        return "sem dado ENSO"
    if f.get("episodio") is not None:
        ep = f["episodio"]
        return (f"EPISÓDIO CONFIRMADO de {ep['fase']} (5 sobreposições consecutivas: "
                f"{ep['inicio']} → {ep['fim']}, pico {float(ep['pico']):+.2f} °C)")
    return ("APENAS LIMIAR ATINGIDO no último trimestre móvel (RONI) — não há episódio "
            "confirmado pela regra de 5 sobreposições consecutivas")


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
st.sidebar.markdown(
    '<div class="noc-side-brand"><span class="dot"></span>'
    '<div><div class="name">Pulso El Niño</div>'
    '<div class="tag">NOC do clima e da energia</div></div></div>',
    unsafe_allow_html=True)
paginas = ["Visão geral", "Brasil agora", "Monitor ENSO", "Monitor Brasil",
           "Inteligência ambiental", "Energia", "Centro de incidentes",
           "Observabilidade dos dados", "Laboratório ML", "Metodologia e fontes"]
pagina = st.sidebar.radio(
    "Navegação", paginas, label_visibility="collapsed",
    format_func=lambda p: f"{ui.ICONE_PAGINA.get(p, '•')}  {p}")
versao = arm.versao_dados()
st.sidebar.markdown("---")
st.sidebar.caption("Legenda de risco (mesma em todas as páginas):")
st.sidebar.markdown(
    " ".join(badge_risco(n) for n in ("BAIXO", "MODERADO", "ELEVADO", "MUITO_ELEVADO",
                                      "DADOS_INSUFICIENTES")),
    unsafe_allow_html=True)
st.sidebar.markdown("---")
st.sidebar.markdown(
    '<div class="noc-side-foot">'
    f'<b>{len(versao)}</b> tabelas tratadas · atualizado '
    f'{str(max((m.get("atualizado_em_utc", "") for m in versao.values()), default="n/d"))[:16]} UTC<br>'
    '<a href="https://github.com/1nocente/pulso-el-nino" target="_blank" rel="noopener">GitHub do projeto</a> · '
    '<a href="https://github.com/1nocente/pulso-el-nino/blob/main/docs/metodologia.md" target="_blank" rel="noopener">Metodologia</a> · '
    '<a href="https://github.com/1nocente/pulso-el-nino/blob/main/docs/fontes.md" target="_blank" rel="noopener">Fontes</a>'
    '</div>', unsafe_allow_html=True)


def cabecalho():
    """Faixa de produto no topo: banner + nome + frase + selo de frescor + aviso."""
    f = fase_atual()
    uri = ui.banner_data_uri()
    img = (f'<img class="noc-hero-img" src="{uri}" alt="Pulso El Niño — NOC do clima e da '
           'energia do Brasil" />') if uri else ""
    selos = []
    agora_d, meta_d = tempo_agora()
    if not agora_d.empty:
        m = dict(meta_d)
        m["idade_cache_s"] = _idade_cache_s(m.get("coletado_em_utc"))
        texto_d, chave_d = _rotulo_frescor(m)
        selos.append(ui.selo_status(f"tempo presente: {texto_d}",
                                    COR_FRESCOR.get(chave_d, ui.COR["neutro"])))
    if f:
        selos.append(ui.selo_status(f["fase"], COR_FASE.get(f["fase"], ui.COR["neutro"])))
        selos.append(ui.selo(f"RONI {f['valor']:+.2f} °C · {f['ref']}", "#17324d"))
    saude = tabela("saude_fontes")
    if not saude.empty:
        ok = int((saude["estado"] == "SAUDAVEL").sum())
        cor_ok = ui.COR["ok"] if ok == len(saude) else ui.COR["atencao"]
        selos.append(ui.selo(f"{ok}/{len(saude)} fontes saudáveis", "#17324d"))
    selos.append(ui.selo("não é alerta oficial", "#3a2a06"))
    st.markdown(
        '<div class="noc-hero pulso-hero">'
        f'{img}<div class="noc-hero-overlay"></div>'
        '<div class="noc-hero-body">'
        '<div class="noc-hero-kicker">Observatório público · ENSO · clima · energia</div>'
        '<div class="noc-hero-title">Pulso <em>El Niño</em></div>'
        '<div class="noc-hero-sub">NOC do clima e da energia do Brasil — El Niño, La Niña e os '
        'sinais que chegam ao Brasil: chuva, seca, calor, fogo e energia.</div>'
        f'<div class="noc-hero-meta">{"".join(selos)}</div>'
        '</div></div>', unsafe_allow_html=True)


def rodape():
    st.markdown(
        '<div class="rodape">Pulso El Niño — observatório público experimental de portfólio. '
        'Cada número tem fonte, data, método e estado de saúde da coleta. '
        'Não é alerta oficial.<br>'
        '<a href="https://github.com/1nocente/pulso-el-nino" target="_blank" rel="noopener">GitHub</a> · '
        '<a href="https://github.com/1nocente/pulso-el-nino/blob/main/docs/fontes.md" target="_blank" rel="noopener">Fontes</a> · '
        '<a href="https://github.com/1nocente/pulso-el-nino/blob/main/docs/metodologia.md" target="_blank" rel="noopener">Metodologia</a> · '
        '<a href="https://github.com/1nocente/pulso-el-nino/blob/main/docs/operacao.md" target="_blank" rel="noopener">Operação</a>'
        '</div>', unsafe_allow_html=True)


aviso()

# --------------------------------------------------------------------------
# 1. Visão geral / wallboard
# --------------------------------------------------------------------------
if pagina == "Visão geral":
    cabecalho()
    f = fase_atual()
    cli = _cli_ultimo()
    saude = _saude_fontes()
    ear = tabela("energia_ear_dia")

    # ---- KPIs (3-4 números que importam) --------------------------------
    k = st.columns(4)
    if f:
        k[0].markdown(ui.kpi(
            "RONI vigente", f"{f['valor']:+.2f}", unidade="°C",
            contexto=f"referência {f['ref']} · NOAA/CPC",
            selo_html=ui.selo_status(f["fase"], COR_FASE.get(f["fase"], ui.COR["neutro"])),
            cor=COR_FASE.get(f["fase"])), unsafe_allow_html=True)
    else:
        k[0].markdown(ui.kpi("RONI vigente", "n/d", contexto="sem dado ENSO tratado",
                             selo_html=ui.selo_status("DESCONHECIDO", ui.COR["neutro"])),
                      unsafe_allow_html=True)
    if not cli.empty:
        n = cli["cidade"].nunique()
        k[1].markdown(ui.kpi(
            "Cidades-sentinela", f"{n}/15", contexto=f"última observação {str(cli['data'].max())[:10]}",
            selo_html=ui.selo("sem interpolação", "#17324d"), cor=ui.COR["frio"]),
            unsafe_allow_html=True)
        k[2].markdown(ui.kpi(
            "Chuva 30 dias (média)", f"{cli['chuva_30d'].mean():.0f}", unidade="mm",
            contexto="média das 15 cidades-sentinela",
            selo_html=ui.selo(f"Tmax média {cli['temp_max_c'].mean():.1f} °C", "#17324d"),
            cor=ui.COR["frio2"]), unsafe_allow_html=True)
    else:
        k[1].markdown(ui.kpi("Cidades-sentinela", "n/d", contexto="sem observação recente"),
                      unsafe_allow_html=True)
        k[2].markdown(ui.kpi("Chuva 30 dias (média)", "n/d", contexto="sem observação recente"),
                      unsafe_allow_html=True)
    if not saude.empty:
        ok = int((saude["estado"] == "SAUDAVEL").sum())
        cor = ui.COR["ok"] if ok == len(saude) else ui.COR["atencao"]
        k[3].markdown(ui.kpi(
            "Fontes saudáveis", f"{ok}/{len(saude)}",
            contexto="saúde NOC por cadência esperada de cada fonte",
            selo_html=ui.selo_status("SAUDAVEL" if ok == len(saude) else "ATENÇÃO", cor),
            cor=cor), unsafe_allow_html=True)
    else:
        k[3].markdown(ui.kpi("Fontes saudáveis", "n/d", contexto="sem tabela de saúde"),
                      unsafe_allow_html=True)

    # ---- Gráfico principal: fase ENSO (RONI) ----------------------------
    st.markdown(ui.secao("Fase ENSO vigente", "RONI — índice relativo NOAA/CPC, últimos 120 meses"),
                unsafe_allow_html=True)
    col_a, col_b = st.columns([2, 1])
    with col_a:
        enso = tabela("enso_indices")
        if not enso.empty:
            r = enso[enso["indice"] == "roni"].sort_values("referencia").tail(120)
            r["data"] = pd.to_datetime(r["referencia"] + "-01")
            fig = go.Figure()
            fig.add_hrect(y0=0.5, y1=max(0.6, r["valor_c"].max() + 0.2), fillcolor=ui.COR["quente"],
                          opacity=0.10, line_width=0)
            fig.add_hrect(y0=-0.5, y1=min(-0.6, r["valor_c"].min() - 0.2), fillcolor=ui.COR["frio2"],
                          opacity=0.10, line_width=0)
            fig.add_trace(go.Scatter(x=r["data"], y=r["valor_c"], mode="lines+markers",
                                     line=dict(color=ui.COR["quente2"], width=2.4), name="RONI",
                                     marker=dict(size=4), fill="tozeroy",
                                     fillcolor="rgba(255,90,43,.08)",
                                     hovertemplate="%{x|%m/%Y} · RONI %{y:+.2f} °C<extra></extra>"))
            fig.add_hline(y=0.5, line_dash="dash", line_color=ui.COR["quente"])
            fig.add_hline(y=-0.5, line_dash="dash", line_color=ui.COR["frio2"])
            ui.layout_noc(fig, altura=380,
                          titulo="RONI — anomalia da temperatura do Pacífico equatorial",
                          subtitulo="linha tracejada = limiar ±0,5 °C (regra NOAA de episódio)",
                          xaxis_title="Mês de referência", yaxis_title="Anomalia (°C)")
            st.plotly_chart(fig, width="stretch")
            st.caption("Índice mensal; não é métrica ao vivo. Fonte: NOAA/CPC.")
        else:
            st.markdown(ui.estado_vazio("◌", "Sem dados ENSO tratados",
                                        "Rode `python scripts/coletar.py noaa` para reconstruir a série."),
                        unsafe_allow_html=True)
    with col_b:
        if f:
            st.markdown(ui.card(
                f'<div class="noc-kpi-label">Leitura da fase</div>'
                f'<div style="font-size:.95rem;color:#fff;font-weight:700;margin-bottom:4px">'
                f'{ui.selo_status(f["fase"], COR_FASE.get(f["fase"], ui.COR["neutro"]))}</div>'
                f'<div class="noc-kpi-ctx">{ui._esc(texto_fase(f))}</div>'
            ), unsafe_allow_html=True)
        if not saude.empty:
            linhas = []
            for _, row in saude.iterrows():
                cor = COR_ESTADO.get(row["estado"], ui.COR["neutro"])
                linhas.append(
                    f'<div class="noc-src-row"><span class="n">'
                    f'<span class="noc-light" style="background:{cor};box-shadow:0 0 8px {cor}"></span>'
                    f'{ui._esc(row["fonte"])}</span>'
                    f'<span class="d">{ui._esc(row["estado"])} · atraso '
                    f'{row.get("atraso_exibido_dias", row.get("atraso_dias"))} d</span></div>')
            st.markdown(ui.card(
                '<div class="noc-kpi-label">Saúde das fontes (NOC)</div>' + "".join(linhas) +
                '<div class="noc-kpi-ctx">Estados calculados por cadência esperada de cada fonte.</div>'),
                unsafe_allow_html=True)

    # ---- Atalhos para as outras páginas ---------------------------------
    st.markdown(ui.secao("Ir para", "cada número tem fonte, data, método e estado de saúde"),
                unsafe_allow_html=True)
    atalhos = [
        ("Brasil agora", "tempo presente ao vivo e alertas oficiais vigentes"),
        ("Monitor ENSO", "RONI, ONI e anomalias semanais do Pacífico"),
        ("Monitor Brasil", "chuva e temperatura nas 15 cidades-sentinela"),
        ("Inteligência ambiental", "índice experimental, SPI e correlação"),
        ("Energia", "EAR/ENA por subsistema do SIN (ONS)"),
        ("Observabilidade dos dados", "saúde, frescor e execuções de coleta"),
    ]
    cols = st.columns(3)
    for i, (nome, desc) in enumerate(atalhos):
        with cols[i % 3]:
            st.markdown(
                f'<div class="noc-shortcut"><div class="t">{ui.ICONE_PAGINA.get(nome, "•")} '
                f'{ui._esc(nome)}</div><div class="d">{ui._esc(desc)}</div></div>',
                unsafe_allow_html=True)

    # ---- Energia (contexto) ---------------------------------------------
    if not ear.empty:
        ear2 = ear.copy()
        ear2["data"] = pd.to_datetime(ear2["data"])
        ult_ear = ear2.sort_values("data").groupby("subsistema").tail(1)
        st.markdown(ui.secao("Energia agora", "Energia Armazenada (EAR) — última observação por "
                            "subsistema do SIN"), unsafe_allow_html=True)
        cols = st.columns(min(4, len(ult_ear)))
        for i, (_, row) in enumerate(ult_ear.iterrows()):
            v = float(row["ear_percentual"])
            cor = ui.COR["ok"] if v >= 70 else (ui.COR["atencao"] if v >= 40 else ui.COR["critico"])
            cols[i % len(cols)].markdown(ui.kpi(
                f"{row['subsistema_nome']}", f"{v:.1f}", unidade="% EAR",
                contexto=f"referência {str(row['data'])[:10]} · ONS",
                selo_html=ui.selo(f"{row['subsistema']}", "#17324d"), cor=cor),
                unsafe_allow_html=True)

    # ---- Resumo do Brasil (tabela) --------------------------------------
    st.markdown(ui.secao("Resumo do Brasil", "última observação por cidade (janela curta)"),
                unsafe_allow_html=True)
    if not cli.empty:
        ult = cli.sort_values("chuva_30d", ascending=False)
        num = ["chuva_30d", "anomalia_chuva_dia", "temp_max_c", "anomalia_temp_max",
               "percentil_chuva_dia"]
        vis = ult[["cidade", "data"] + num].copy()
        vis[num] = vis[num].astype(float).round(1)
        st.dataframe(vis, width="stretch", hide_index=True)
    else:
        st.markdown(ui.estado_vazio("◌", "Sem observações recentes",
                                    "Rode `python scripts/coletar.py open_meteo` e "
                                    "`python scripts/reconstruir.py`."), unsafe_allow_html=True)
    rodape()

# --------------------------------------------------------------------------
# 1b. Brasil agora — tempo presente (Open-Meteo) e avisos oficiais (INMET)
# --------------------------------------------------------------------------
elif pagina == "Brasil agora":
    st.markdown(ui.secao("Brasil agora", "tempo presente e alertas oficiais vigentes"),
                unsafe_allow_html=True)
    st.caption("Tempo presente: Open-Meteo Forecast API, bloco `current` (modelo numérico, "
               "não estação e não reanálise). Avisos: feed RSS oficial do INMET "
               "(apiprevmet3.inmet.gov.br/avisos/rss), reproduzidos como a fonte publica. "
               "Marcadores pontuais nas 15 cidades-sentinela — NÃO há interpolação para o país inteiro.")

    agora_ts = pd.Timestamp.now(tz="UTC").to_pydatetime()
    agora, meta_agora = tempo_agora()
    avisos, meta_avisos = avisos_inmet()

    # ---- 1) Tempo presente -------------------------------------------------
    st.markdown(ui.secao("Tempo presente", "15 cidades-sentinela"), unsafe_allow_html=True)
    if agora.empty:
        st.markdown(ui.estado_vazio("◌", "Sem leitura de tempo presente",
                                    "Rode `python scripts/coletar.py open_meteo`."),
                    unsafe_allow_html=True)
    else:
        coleta_max = agora["coletado_em_utc"].max()
        emis_max = agora["emitido_em_utc"].max()
        meta_agora["idade_cache_s"] = _idade_cache_s(meta_agora.get("coletado_em_utc"))
        texto_badge, chave_cor = _rotulo_frescor(meta_agora)
        c0 = st.columns([1.4, 1.6, 3, 3])
        c0[0].markdown(ui.selo_status(texto_badge, COR_FRESCOR.get(chave_cor, ui.COR["neutro"])),
                       unsafe_allow_html=True)
        c0[1].caption(f"origem: {meta_agora['origem']} · tolerância "
                      f"{meta_agora['tolerancia_min']} min")
        c0[2].caption(f"emitido pela fonte: {fmt_brasilia(emis_max)}")
        c0[3].caption(f"coletado pelo sistema: {fmt_brasilia(coleta_max)}")
        if meta_agora["origem"] == "fallback":
            st.warning(f"Busca ao vivo falhou ({meta_agora.get('erro')}). Exibindo o último "
                       "Parquet local — dado antigo, rotulado como FALLBACK, não é tempo real.")
        elif meta_agora["origem"] == "cache":
            st.caption(f"Resposta ao vivo em cache de 2 min ({meta_agora['minutos']:.0f} min).")
        st.caption("Cobertura: 15 pontos (capitais-sentinela). Cada marcador é a leitura do "
                   "modelo para aquele ponto; o mapa não representa o território todo.")

        regioes = ["Todas"] + sorted(agora["regiao"].dropna().unique().tolist())
        ufs = ["Todas"] + sorted(agora["uf"].dropna().unique().tolist())
        f1, f2 = st.columns(2)
        regiao_sel = f1.selectbox("Filtrar por região", regioes, key="ag_regiao")
        uf_sel = f2.selectbox("Filtrar por UF", ufs, key="ag_uf")
        vis = agora.copy()
        if regiao_sel != "Todas":
            vis = vis[vis["regiao"] == regiao_sel]
        if uf_sel != "Todas":
            vis = vis[vis["uf"] == uf_sel]
        vis = vis.dropna(subset=["temperatura_c"])

        if not vis.empty:
            # Cards por região: leitura rápida (o que está acontecendo agora)
            por_regiao = (vis.sort_values("temperatura_c", ascending=False)
                          .groupby("regiao").head(3))
            cols = st.columns(min(3, max(1, vis["regiao"].nunique())))
            for i, (reg, g) in enumerate(por_regiao.groupby("regiao")):
                quente = g.sort_values("temperatura_c", ascending=False).iloc[0]
                fria = g.sort_values("temperatura_c").iloc[0]
                cols[i % len(cols)].markdown(ui.kpi(
                    f"Região {reg}", f"{quente['temperatura_c']:.1f}", unidade="°C",
                    contexto=f"máx. {quente['nome']} · mín. {fria['nome']} {fria['temperatura_c']:.1f} °C",
                    selo_html=ui.selo(quente.get("weather_texto") or "n/d", "#17324d"),
                    cor=ui.COR["quente"] if quente["temperatura_c"] >= 30 else ui.COR["frio"]),
                    unsafe_allow_html=True)
            mapa = px.scatter_map(
                vis, lat="lat_modelo", lon="lon_modelo", color="temperatura_c",
                hover_name="nome", hover_data={"uf": True, "regiao": True,
                                               "sensacao_c": True, "umidade_pct": True,
                                               "weather_texto": True, "temperatura_c": True},
                color_continuous_scale=[[0, "#1b4b6b"], [0.35, "#35c8ff"], [0.6, "#ffb020"],
                                        [1, "#ff3b1f"]],
                range_color=(-5, 45), zoom=3.4,
                center={"lat": -15.0, "lon": -52.0}, height=520,
                map_style="carto-darkmatter",
                labels={"temperatura_c": "Temp. (°C)"})
            ui.layout_noc(mapa, altura=520,
                          titulo="Tempo presente — marcadores pontuais (Open-Meteo current)",
                          subtitulo="pontos = 15 cidades-sentinela; cor = temperatura (°C)")
            mapa.update_layout(coloraxis_colorbar=dict(
                title="°C", thickness=12, len=0.7, tickfont=dict(color="#9fb3c8"),
                title_font=dict(color="#9fb3c8")))
            st.plotly_chart(mapa, width="stretch")
            st.caption("Pontos = 15 cidades-sentinela (3 por região). Sem interpolação. "
                       "Lat/lon exibidos são o centroide do pixel do modelo, não a estação.")

            tab = vis[["nome", "uf", "regiao", "temperatura_c", "sensacao_c", "umidade_pct",
                       "precipitacao_mm", "weather_texto", "emitido_em_utc", "coletado_em_utc"]].copy()
            tab["emitido (BRT)"] = tab["emitido_em_utc"].map(fmt_brasilia)
            tab["coletado (BRT)"] = tab["coletado_em_utc"].map(fmt_brasilia)
            tab = tab.drop(columns=["emitido_em_utc", "coletado_em_utc"]).rename(columns={
                "nome": "Cidade", "uf": "UF", "regiao": "Região",
                "temperatura_c": "Temp. (°C)", "sensacao_c": "Sensação (°C)",
                "umidade_pct": "Umidade (%)", "precipitacao_mm": "Chuva (mm)",
                "weather_texto": "Tempo"})
            st.dataframe(tab.round(1), width="stretch", hide_index=True)
        else:
            st.markdown(ui.estado_vazio("◌", "Nenhuma cidade no filtro",
                                        "Escolha outra região/UF."), unsafe_allow_html=True)

    # ---- 2) Avisos oficiais vigentes (INMET) -------------------------------
    st.markdown(ui.secao("Alertas oficiais vigentes", "INMET — feed RSS oficial"),
                unsafe_allow_html=True)
    st.caption("Fonte: feed RSS oficial do INMET. Texto, severidade e áreas são os da fonte; "
               "o Pulso El Niño não cria nem edita alertas.")
    if avisos.empty:
        st.markdown(ui.estado_vazio("◌", "Sem avisos na tabela tratada",
                                    "Rode `python scripts/coletar.py inmet`."),
                    unsafe_allow_html=True)
    else:
        coleta_av = avisos["coletado_em_utc"].max()
        meta_avisos["idade_cache_s"] = _idade_cache_s(meta_avisos.get("coletado_em_utc"))
        texto_badge_av, chave_cor_av = _rotulo_frescor(meta_avisos)
        ca = st.columns([1.4, 1.6, 3, 3])
        ca[0].markdown(ui.selo_status(texto_badge_av,
                                      COR_FRESCOR.get(chave_cor_av, ui.COR["neutro"])),
                       unsafe_allow_html=True)
        ca[1].caption(f"origem: {meta_avisos['origem']} · tolerância "
                      f"{meta_avisos['tolerancia_min']} min")
        ca[2].caption(f"coletado pelo sistema: {fmt_brasilia(coleta_av)}")
        ca[3].caption(f"avisos no feed: {len(avisos)}")
        if meta_avisos["origem"] == "fallback":
            st.warning(f"Busca ao vivo do RSS falhou ({meta_avisos.get('erro')}). Exibindo o "
                       "último Parquet local — rotulado como FALLBACK, não é tempo real.")
        lista = avisos.to_dict("records")
        inmet.marcar_vigencia(lista, agora_ts)
        vigentes = [a for a in lista if a["vigente"]]
        historico = sorted([a for a in lista if not a["vigente"]],
                           key=lambda a: str(a.get("fim_utc") or ""), reverse=True)
        ver_hist = st.toggle(f"Ver histórico recente (expirados: {len(historico)})",
                             value=False, key="inmet_hist")
        cont = inmet.resumo_por_severidade(lista, apenas_vigentes=True)
        st.markdown(" ".join(
            f"{ui.selo_status(f'{k}: {v}', inmet.COR_SEVERIDADE[k])}" for k, v in cont.items()
        ), unsafe_allow_html=True)
        if not vigentes:
            st.markdown(ui.estado_vazio("◌", "Sem avisos vigentes na fonte oficial",
                                        "Isto não significa risco zero: significa apenas que o feed "
                                        "do INMET não tem aviso vigente no momento da coleta."),
                        unsafe_allow_html=True)
        mostrar = vigentes if not ver_hist else (vigentes + historico)
        for a in mostrar:
            cor_sev = inmet.COR_SEVERIDADE.get(a["severidade"], "#495057")
            with st.expander(f"{a['evento']} — {a['severidade']}" +
                             ("" if a["vigente"] else " (expirado)"),
                             expanded=bool(a["vigente"])):
                st.markdown(
                    f'<div class="noc-alert" style="border-left-color:{cor_sev}">'
                    f'<div class="noc-alert-h">'
                    f'{ui.selo_status(a["severidade"], cor_sev)}'
                    f'{ui.selo_status("VIGENTE" if a["vigente"] else "EXPIRADO", ui.COR["ok"] if a["vigente"] else ui.COR["neutro"])}'
                    f'</div>'
                    f'<div class="noc-alert-d">{ui._esc(a.get("descricao") or "")}</div>'
                    f'<div class="noc-alert-m">Emitido pela fonte em: {fmt_brasilia(a.get("inicio_utc"))} · '
                    f'válido até: {fmt_brasilia(a.get("fim_utc"))} · '
                    f'coletado pelo sistema em: {fmt_brasilia(a.get("coletado_em_utc"))}</div>'
                    '</div>', unsafe_allow_html=True)
                if a.get("areas"):
                    st.caption(f"Áreas afetadas (como na fonte): {a['areas']}")
                if a.get("link_grafico") or a.get("link"):
                    st.markdown(f"[Abrir aviso oficial no INMET]({a.get('link_grafico') or a.get('link')})")
        if ver_hist and not historico:
            st.caption("Nenhum aviso expirado no feed.")

    # ---- 3) Registros públicos da Defesa Civil (IDAP) ----------------------
    st.markdown(ui.secao("Registros públicos da Defesa Civil", "IDAP"),
                unsafe_allow_html=True)
    st.caption("Reflete o **cadastro oficial** publicado pela Defesa Civil (IDAP — Interface de "
               "Divulgação de Alertas Públicos), com o canal informado pela fonte (Cell Broadcast, "
               "SMS, etc.). **Não é interceptação direta de sinal de celular** e não é alerta em "
               "tempo real.")
    idap = tabela("idap_alertas")
    if idap.empty:
        st.markdown(ui.estado_vazio("◌", "Sem registros do IDAP coletados",
                                    "O canal de dados abertos do IDAP ainda não foi validado neste "
                                    "projeto — nenhum registro é inventado.",
                                    "Quando houver um endpoint público validado, os registros "
                                    "aparecem aqui com canal, município, data/hora e link oficial."),
                    unsafe_allow_html=True)
    else:
        st.dataframe(idap, width="stretch", hide_index=True)

# --------------------------------------------------------------------------
# 2. Monitor ENSO
# --------------------------------------------------------------------------
elif pagina == "Monitor ENSO":
    st.markdown(ui.secao("Monitor ENSO", "Pacífico — RONI, ONI e anomalias semanais"),
                unsafe_allow_html=True)
    enso = tabela("enso_indices")
    if enso.empty:
        st.markdown(ui.estado_vazio("◌", "Sem dados ENSO tratados",
                                    "Rode `python scripts/coletar.py noaa`."),
                    unsafe_allow_html=True)
        st.stop()
    abas = st.tabs(["RONI (principal)", "ONI (comparação)", "Semanal Niño", "Episódios"])
    with abas[0]:
        r = enso[enso["indice"] == "roni"].sort_values("referencia")
        r["data"] = pd.to_datetime(r["referencia"] + "-01")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=r["data"], y=r["valor_c"], mode="lines", name="RONI",
                                 line=dict(color=ui.COR["quente2"], width=1.8),
                                 hovertemplate="%{x|%m/%Y} · %{y:+.2f} °C<extra></extra>"))
        fig.add_hline(y=0.5, line_dash="dash", line_color=ui.COR["quente"])
        fig.add_hline(y=-0.5, line_dash="dash", line_color=ui.COR["frio2"])
        ui.layout_noc(fig, altura=420,
                      titulo="RONI — índice relativo NOAA (1950–presente)",
                      subtitulo="linha tracejada = limiar ±0,5 °C",
                      xaxis_title="Mês de referência", yaxis_title="Anomalia (°C)")
        st.plotly_chart(fig, width="stretch")
        st.caption(f"Último valor: {r.iloc[-1]['valor_c']:+.2f} °C em {r.iloc[-1]['referencia']} · "
                   f"fase: {an.classificar_enso(float(r.iloc[-1]['valor_c']))} · Fonte: NOAA/CPC. "
                   f"{texto_fase(fase_atual())}.")
    with abas[1]:
        o = enso[enso["indice"] == "oni"].sort_values("referencia")
        o["data"] = pd.to_datetime(o["referencia"] + "-01")
        fig = px.line(o, x="data", y="valor_c",
                      title="ONI — Oceanic Niño Index (base 30 anos)")
        ui.layout_noc(fig, altura=420, titulo="ONI — Oceanic Niño Index (base 30 anos)",
                      subtitulo="índice complementar histórico; RONI é o índice oficial atual",
                      xaxis_title="Mês de referência", yaxis_title="Anomalia (°C)")
        st.plotly_chart(fig, width="stretch")
        st.caption("ONI é complementar histórico; RONI é o índice oficial atual da NOAA.")
    with abas[2]:
        sem = enso[enso["indice"].str.startswith("semanal")].copy()
        sem["regiao"] = sem["indice"].str.replace("semanal_", "")
        sem["data"] = pd.to_datetime(sem["referencia"])
        fig = px.line(sem[sem["data"] >= sem["data"].max() - pd.Timedelta(days=730)],
                      x="data", y="valor_c", color="regiao")
        ui.layout_noc(fig, altura=420,
                      titulo="Anomalia semanal por região Niño (últimos 2 anos)",
                      subtitulo="NOAA/CPC wksst9120.for · semana centrada na data indicada",
                      xaxis_title="Semana", yaxis_title="Anomalia (°C)")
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
    st.markdown(ui.secao("Monitor Brasil", "15 cidades-sentinela — 3 capitais por região"),
                unsafe_allow_html=True)
    st.caption("3 capitais por região geográfica. Capitais não representam a região inteira; "
               "fonte Open-Meteo (reanálise ERA5), não estação oficial.")
    _cli_ult = tabela("clima_cidade_dia")
    _ult_data = pd.to_datetime(_cli_ult["data_local"]).max() if not _cli_ult.empty else None
    if _ult_data is not None:
        st.markdown(
            ui.card(
                f'<div class="noc-kpi-label">Latência da reanálise ERA5</div>'
                f'<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">'
                f'{ui.selo_status("LATÊNCIA ESPERADA", ui.COR["frio"])}'
                f'<span style="font-size:.86rem;color:#cfe0f2">Última data disponível: '
                f'<b>{_ult_data.strftime("%d/%m/%Y")}</b> · latência esperada de 5 dias da '
                f'reanálise ERA5 (ECMWF/Copernicus)</span></div>'
                f'<div class="noc-kpi-ctx">É por isso que o Monitor Brasil nunca mostra "ontem": '
                f'a reanálise publica com ~5 dias de atraso por construção.</div>'),
            unsafe_allow_html=True)
    cli = tabela("clima_cidade_dia")
    prev = tabela("previsao_cidade_dia")
    if cli.empty:
        st.markdown(ui.estado_vazio("◌", "Sem dados climáticos tratados",
                                    "Rode `python scripts/coletar.py open_meteo`."),
                    unsafe_allow_html=True)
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
                         color_continuous_scale="Blues", zoom=3.4, height=520,
                         center={"lat": -15.0, "lon": -52.0},
                         map_style="carto-darkmatter",
                         labels={"chuva_mm": "Chuva (mm)", "chuva_30d": "Chuva 30 d (mm)"})
    ui.layout_noc(fig, altura=520,
                  titulo="Cidades-sentinela — chuva diária recente (mm)",
                  subtitulo="cor = chuva do dia (mm) · tamanho = chuva acumulada em 30 dias (mm)")
    st.plotly_chart(fig, width="stretch")
    st.markdown(ui.secao("Série diária", "chuva e temperatura máxima por cidade"),
                unsafe_allow_html=True)
    if cid_sel != "Todas":
        s = filtrado.sort_values("data")
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(x=s["data"], y=s["chuva_mm"], name="Chuva (mm)",
                              marker_color=ui.COR["frio"]))
        fig2.add_trace(go.Scatter(x=s["data"], y=s["temp_max_c"], name="Tmax (°C)", yaxis="y2",
                                  line=dict(color=ui.COR["quente2"])))
        ui.layout_noc(fig2, altura=380, titulo=f"{cid_sel} — chuva e temperatura máxima",
                      xaxis_title="Data", yaxis=dict(title="Chuva (mm)"),
                      yaxis2=dict(title="Tmax (°C)", overlaying="y", side="right",
                                  gridcolor="rgba(0,0,0,0)"))
        st.plotly_chart(fig2, width="stretch")
    else:
        st.markdown(ui.estado_vazio("◌", "Selecione uma cidade",
                                    "Escolha a cidade no filtro acima para ver a série diária."),
                    unsafe_allow_html=True)
    st.markdown(ui.secao("Última observação por cidade", "chuva, temperatura e anomalias"),
                unsafe_allow_html=True)
    num = ["chuva_mm", "chuva_30d", "temp_max_c", "temp_min_c", "anomalia_chuva_dia",
           "anomalia_temp_max", "percentil_chuva_dia"]
    vis = ult[["nome", "data"] + num].copy()
    vis[num] = vis[num].astype(float).round(1)
    st.dataframe(vis, width="stretch", hide_index=True)
    st.caption("Dia climático no fuso local da cidade. Ausente ≠ zero.")
    if not prev.empty:
        st.markdown(ui.secao("Previsão", "Open-Meteo Forecast — modelo, não observação"),
                    unsafe_allow_html=True)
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
    st.markdown(ui.secao("Inteligência ambiental", "anomalias, percentis e índice experimental"),
                unsafe_allow_html=True)
    st.caption("Anomalias, percentis e índice experimental. Metodologia em docs/metodologia.md.")
    _amb = tabela("clima_cidade_dia")
    if not _amb.empty:
        _amb_ult = pd.to_datetime(_amb["data_local"]).max()
        st.markdown(
            ui.card(
                f'<div class="noc-kpi-label">Latência da reanálise ERA5</div>'
                f'<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">'
                f'{ui.selo_status("LATÊNCIA ESPERADA", ui.COR["frio"])}'
                f'<span style="font-size:.86rem;color:#cfe0f2">Fonte de chuva/temperatura: reanálise '
                f'ERA5 (Open-Meteo). Última data disponível: <b>{_amb_ult.strftime("%d/%m/%Y")}</b> '
                f'— latência esperada de 5 dias da reanálise (ECMWF/Copernicus): a reanálise não é '
                f'dado de hoje.</span></div>'),
            unsafe_allow_html=True)
    cli = tabela("clima_anomalias_cidade_dia")
    if cli.empty:
        st.markdown(ui.estado_vazio("◌", "Sem dados de anomalias",
                                    "Rode `python scripts/reconstruir.py`."),
                    unsafe_allow_html=True)
        st.stop()
    cli["nome"] = cli["cidade"].map(lambda c: cid.POR_CODIGO[c].nome if c in cid.POR_CODIGO else c)
    st.markdown(ui.secao("Anomalia de temperatura máxima", "última observação por cidade"),
                unsafe_allow_html=True)
    ult = cli.sort_values("data").groupby("nome").tail(1).sort_values("anomalia_temp_max")
    fig = px.bar(ult, x="anomalia_temp_max", y="nome", orientation="h",
                 color="anomalia_temp_max",
                 color_continuous_scale=[[0, "#1b4b6b"], [0.4, "#35c8ff"], [0.6, "#ffb020"],
                                         [1, "#ff3b1f"]])
    ui.layout_noc(fig, altura=460,
                  titulo="Diferença vs média da janela curta (~40 dias)",
                  subtitulo="NÃO é climatologia histórica · cor = anomalia (°C)")
    st.plotly_chart(fig, width="stretch")
    st.markdown(ui.secao("Percentil de chuva diária", "última observação por cidade"),
                unsafe_allow_html=True)
    fig2 = px.bar(ult.sort_values("percentil_chuva_dia"), x="percentil_chuva_dia", y="nome",
                  orientation="h", color="percentil_chuva_dia", color_continuous_scale="Blues")
    ui.layout_noc(fig2, altura=460,
                  titulo="Percentil empírico dentro da janela curta (~40 dias)",
                  subtitulo="100 = chuva no topo da janela · cor = percentil")
    st.plotly_chart(fig2, width="stretch")
    st.caption("Janela curta (~40 dias): percentis e diferenças são vs. a média da janela — NÃO são "
               "climatologia histórica. Para seca histórica use o SPI Experimental (CHIRPS, 30 anos) "
               "no Laboratório ML.")
    st.markdown(ui.secao("Índice experimental por setor", "faixas heurísticas 0–100"),
                unsafe_allow_html=True)
    idx = tabela("indice_setor_dia")
    if idx.empty:
        st.markdown(ui.estado_vazio("◌", "Índice experimental ainda não calculado",
                                    "Rode `python scripts/reconstruir.py`."),
                    unsafe_allow_html=True)
    else:
        setor = st.selectbox("Setor", sorted(idx["setor"].unique().tolist()))
        d = idx[idx["setor"] == setor].sort_values("score", ascending=False)
        vis = d[["escopo", "data", "score", "nivel", "cobertura", "versao_metodologia"]].copy()
        st.dataframe(vis.style.map(lambda v: f"color:{cor_risco(v)};font-weight:600",
                                   subset=["nivel"]),
                     width="stretch", hide_index=True)
        st.markdown(" ".join(badge_risco(n) for n in
                             ("BAIXO", "MODERADO", "ELEVADO", "MUITO_ELEVADO",
                              "DADOS_INSUFICIENTES")), unsafe_allow_html=True)
        st.caption("Faixas heurísticas (0–25 BAIXO, 25–50 MODERADO, 50–75 ELEVADO, 75–100 MUITO ELEVADO). "
                   "Não é probabilidade de enchente, incêndio ou apagão. Só é calculado com cobertura ≥ 80% "
                   "e componentes essenciais presentes; senão 'dados insuficientes'.")

# --------------------------------------------------------------------------
# 5. Energia
# --------------------------------------------------------------------------
elif pagina == "Energia":
    st.markdown(ui.secao("Energia", "EAR/ENA por subsistema do SIN — ONS Dados Abertos"),
                unsafe_allow_html=True)
    st.caption("Fonte: ONS Dados Abertos (CC-BY). Subsistemas NE, N, SE, S do SIN. "
               "EAR/ENA não medem apagão e não devem ser copiadas para regiões do IBGE.")
    ear = tabela("energia_ear_dia")
    ena = tabela("energia_ena_dia")
    if ear.empty:
        st.markdown(ui.estado_vazio("◌", "Sem dados de energia",
                                    "Rode `python scripts/coletar.py ons`."),
                    unsafe_allow_html=True)
        st.stop()
    ear["data"] = pd.to_datetime(ear["data"])
    ult = ear.sort_values("data").groupby("subsistema").tail(1)

    # ---- Gauge de EAR por subsistema (leitura imediata) -------------------
    st.markdown(ui.secao("Energia Armazenada (EAR)", "última observação por subsistema — %"),
                unsafe_allow_html=True)
    ordem = ["SE", "S", "N", "NE"]
    subs = [s_ for s_ in ordem if s_ in set(ult["subsistema"])] + \
        [s_ for s_ in ult["subsistema"].unique() if s_ not in ordem]
    cols = st.columns(min(4, len(subs)))
    for i, sub in enumerate(subs):
        row = ult[ult["subsistema"] == sub].iloc[0]
        v = float(row["ear_percentual"])
        cor = ui.COR["ok"] if v >= 70 else (ui.COR["atencao"] if v >= 40 else ui.COR["critico"])
        g = go.Figure(go.Indicator(
            mode="gauge+number",
            value=v,
            number=dict(suffix=" %", font=dict(size=28, color="#ffffff")),
            gauge=dict(
                axis=dict(range=[0, 100], tickcolor="#2a4a70",
                          tickfont=dict(color="#8fa6bd", size=9), dtick=25),
                bar=dict(color=cor, thickness=0.28),
                bgcolor="rgba(0,0,0,0)", borderwidth=0,
                steps=[dict(range=[0, 40], color="rgba(255,77,94,.10)"),
                       dict(range=[40, 70], color="rgba(255,176,32,.10)"),
                       dict(range=[70, 100], color="rgba(61,220,151,.10)")],
                threshold=dict(line=dict(color="#e8f0fa", width=1), thickness=0.75, value=v),
            ),
            domain=dict(x=[0, 1], y=[0, 1]),
        ))
        ui.layout_noc(g, altura=210)
        g.update_layout(margin=dict(l=18, r=18, t=34, b=6),
                        title=dict(text=f"<span style='color:#e8f0fa;font-size:13px;font-weight:700'>"
                                        f"{row['subsistema_nome']} ({row['subsistema']})</span>",
                                   x=0.5, xanchor="center", y=0.98, yanchor="top",
                                   font=dict(size=13)))
        cols[i % len(cols)].plotly_chart(g, width="stretch")
    st.caption(f"Referência: {str(ult['data'].max())[:10]} · ONS. Faixas visuais: "
               "verde ≥ 70%, âmbar 40–70%, vermelho < 40% (leitura visual, não é alerta oficial).")

    # ---- Séries ----------------------------------------------------------
    fig = px.line(ear.sort_values("data"), x="data", y="ear_percentual", color="subsistema")
    ui.layout_noc(fig, altura=420,
                  titulo="Energia Armazenada (EAR) — % por subsistema",
                  subtitulo="ONS Dados Abertos · série diária",
                  xaxis_title="Data", yaxis_title="EAR (% do máximo)")
    st.plotly_chart(fig, width="stretch")
    if not ena.empty:
        ena["data"] = pd.to_datetime(ena["data"])
        fig2 = px.line(ena.sort_values("data"), x="data", y="ena_bruta_pct_mlt",
                       color="subsistema")
        ui.layout_noc(fig2, altura=420,
                      titulo="Energia Natural Afluente (ENA) — % da MLT",
                      subtitulo="quanto a água que chega aos reservatórios representa da média histórica",
                      xaxis_title="Data", yaxis_title="ENA (% da MLT)")
        st.plotly_chart(fig2, width="stretch")
    st.markdown(ui.secao("Última observação por subsistema", "valores em % e MW-mês"),
                unsafe_allow_html=True)
    num = ["ear_percentual", "ear_mwmes", "ear_max_mwmes"]
    vis = ult[["subsistema", "subsistema_nome", "data"] + num].copy()
    vis[num] = vis[num].astype(float).round(1)
    st.dataframe(vis, width="stretch", hide_index=True)
    st.caption("EAR = energia armazenada; ENA = energia natural afluente. Não são probabilidade de apagão.")

# --------------------------------------------------------------------------
# 6. Centro de incidentes
# --------------------------------------------------------------------------
elif pagina == "Centro de incidentes":
    st.markdown(ui.secao("Centro de incidentes", "técnicos e ambientais, separados"),
                unsafe_allow_html=True)
    st.caption("Incidentes técnicos (infraestrutura de dados) separados de observações ambientais. "
               "Incidente ambiental é episódio observado, não desastre confirmado.")
    incd = tabela("incidentes")
    if incd.empty:
        st.markdown(ui.estado_vazio("✓", "Nenhum incidente aberto no período",
                                    "Sem incidentes técnicos ou ambientais registrados."),
                    unsafe_allow_html=True)
    else:
        tec = incd[incd["categoria"] == "tecnico"]
        amb_i = incd[incd["categoria"] == "ambiental"]
        k = st.columns(3)
        k[0].markdown(ui.kpi("Incidentes técnicos", str(len(tec)),
                             contexto="falha de coleta/qualidade — problema do sistema",
                             selo_html=ui.selo_status("INFO", ui.COR["frio"])),
                      unsafe_allow_html=True)
        k[1].markdown(ui.kpi("Episódios ambientais", str(len(amb_i)),
                             contexto="observação do mundo (ex.: seca SPI-3)",
                             selo_html=ui.selo_status("OBSERVADO", ui.COR["quente"])),
                      unsafe_allow_html=True)
        k[2].markdown(ui.kpi("Total de registros", str(len(incd)),
                             contexto="incidentes + episódios observados"),
                      unsafe_allow_html=True)
        cat = st.radio("Categoria", ["Todos", "tecnico", "ambiental"], horizontal=True)
        d = incd if cat == "Todos" else incd[incd["categoria"] == cat]
        if d.empty:
            st.markdown(ui.estado_vazio("◌", "Nenhum registro nesta categoria",
                                        "Troque o filtro de categoria."),
                        unsafe_allow_html=True)
        else:
            for _, row in d.sort_values("detectado_em", ascending=False).head(12).iterrows():
                cor = ui.COR["critico"] if str(row.get("severidade")) in ("CRITICA", "ALTA") else (
                    ui.COR["atencao"] if str(row.get("severidade")) == "MEDIA" else ui.COR["frio"])
                st.markdown(
                    f'<div class="noc-alert" style="border-left-color:{cor}">'
                    f'<div class="noc-alert-h">'
                    f'{ui.selo_status(str(row.get("severidade")), cor)}'
                    f'{ui.selo_status(str(row.get("status")), ui.COR["neutro"])}'
                    f'<span class="noc-alert-t">{ui._esc(row.get("tipo"))} · '
                    f'{ui._esc(row.get("escopo"))}</span></div>'
                    f'<div class="noc-alert-d">{ui._esc(row.get("descricao"))}</div>'
                    f'<div class="noc-alert-m">detectado em {str(row.get("detectado_em"))[:16]}'
                    + (f' · encerrado em {str(row.get("encerrado_em"))[:16]}'
                       if row.get("encerrado_em") and str(row.get("encerrado_em")) != "nan" else "")
                    + '</div></div>', unsafe_allow_html=True)
            st.dataframe(d[["id", "categoria", "tipo", "escopo", "severidade", "status",
                            "detectado_em", "descricao"]], width="stretch", hide_index=True)
            st.caption("Severidades: INFO, BAIXA, MEDIA, ALTA, CRITICA. Definições em docs/operacao.md.")
    st.markdown(ui.secao("Incidentes ambientais observados (seca — SPI-3, CHIRPS)",
                         "histerese: entra com SPI-3 ≤ −1,0 e recupera com SPI-3 > −0,5"),
                unsafe_allow_html=True)
    amb = incd[incd["categoria"] == "ambiental"] if not incd.empty else pd.DataFrame()
    if amb.empty:
        st.markdown(ui.estado_vazio("◌", "Nenhum episódio de seca (SPI-3 ≤ −1) registrado",
                                    "Sem episódios no histórico recente."),
                    unsafe_allow_html=True)
    else:
        st.dataframe(amb[["id", "tipo", "escopo", "severidade", "status", "detectado_em",
                          "encerrado_em", "descricao"]], width="stretch", hide_index=True)
        st.caption("Histerese: entra com SPI-3 ≤ −1,0 e recupera com SPI-3 > −0,5. Episódio "
                   "observado, não desastre confirmado. Fonte: CHIRPS v3.0.")
    st.markdown(ui.secao("Incidentes ambientais observados (fogo)", "focos de calor do INPE"),
                unsafe_allow_html=True)
    fogo = tabela("fogo_dia")
    if not fogo.empty:
        if "parcial" not in fogo.columns:
            fogo["parcial"] = False
        parciais = fogo[fogo["parcial"].astype(bool)]
        completos = fogo[~fogo["parcial"].astype(bool)]
        if not parciais.empty:
            st.info(f"Excluído do ranking: {parciais['data'].nunique()} dia(s) parcial(is) "
                    f"({', '.join(sorted(parciais['data'].astype(str).unique()))}) — arquivo do dia em "
                    "andamento no INPE, não comparável com dia completo.")
        if completos.empty:
            st.markdown(ui.estado_vazio("◌", "Nenhum dia completo de focos disponível",
                                        "Ranking exige dias completos do INPE."),
                        unsafe_allow_html=True)
        else:
            d = completos.sort_values("focos", ascending=False).head(10)
            st.dataframe(d[["data", "estado", "bioma", "focos", "satelites_referencia"]],
                         width="stretch", hide_index=True)
        st.caption("Foco de calor = pixel quente de satélite (INPE). Não é incêndio confirmado nem área queimada. "
                   "Ranking usa apenas dias completos (parcial=True fica fora).")

# --------------------------------------------------------------------------
# 7. Observabilidade dos dados
# --------------------------------------------------------------------------
elif pagina == "Observabilidade dos dados":
    st.markdown(ui.secao("Observabilidade dos dados", "saúde, frescor e execuções de coleta"),
                unsafe_allow_html=True)
    saude = _saude_fontes()
    if saude.empty:
        st.markdown(ui.estado_vazio("◌", "Sem dados de saúde",
                                    "Rode `python scripts/reconstruir.py`."),
                    unsafe_allow_html=True)
        st.stop()
    st.caption("Quatro datas separadas: referência (período do dado), fim do período, "
               "publicação esperada (fim + defasagem da fonte) e última coleta bem-sucedida. "
               "O atraso é medido desde a publicação esperada.")
    ok = int((saude["estado"] == "SAUDAVEL").sum())
    k = st.columns(3)
    k[0].markdown(ui.kpi("Fontes monitoradas", str(len(saude)),
                         contexto="cada fonte com cadência e tolerância próprias"),
                  unsafe_allow_html=True)
    k[1].markdown(ui.kpi("Fontes saudáveis", f"{ok}/{len(saude)}",
                         contexto="atraso dentro da tolerância da cadência",
                         selo_html=ui.selo_status("SAUDAVEL" if ok == len(saude) else "ATENÇÃO",
                                                  ui.COR["ok"] if ok == len(saude) else ui.COR["atencao"]),
                         cor=ui.COR["ok"] if ok == len(saude) else ui.COR["atencao"]),
                  unsafe_allow_html=True)
    k[2].markdown(ui.kpi("Fontes em atenção", str(len(saude) - ok),
                         contexto="ATRASADO, DEGRADADO ou INDISPONIVEL",
                         selo_html=ui.selo_status("ATENÇÃO" if ok < len(saude) else "OK",
                                                  ui.COR["atencao"] if ok < len(saude) else ui.COR["ok"]),
                         cor=ui.COR["atencao"] if ok < len(saude) else ui.COR["ok"]),
                  unsafe_allow_html=True)
    for _, row in saude.iterrows():
        cor = COR_ESTADO.get(row["estado"], ui.COR["neutro"])
        st.markdown(
            f'<div class="noc-card" style="border-left:3px solid {cor};margin-bottom:8px">'
            f'<div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;'
            f'align-items:center">'
            f'<span style="font-weight:700;color:#fff">{ui._esc(row["fonte"])}</span>'
            f'{ui.selo_status(row["estado"], cor)}</div>'
            f'<div class="noc-kpi-ctx">ref.: {ui._esc(row.get("referencia", "n/d"))} · '
            f'fim: {ui._esc(row.get("fim_periodo", "n/d"))} · pub. esperada: '
            f'{ui._esc(row.get("publicacao_esperada", "n/d"))} · última coleta: '
            f'{ui._esc(str(row.get("ultima_coleta_utc", "n/d"))[:16])} · '
            f'{ui._esc(_texto_atraso(row))}</div></div>', unsafe_allow_html=True)
    st.markdown(ui.secao("Execuções do pipeline", "últimas 50 execuções registradas"),
                unsafe_allow_html=True)
    ex = tabela("execucoes_pipeline")
    if not ex.empty:
        st.dataframe(ex.sort_values("inicio_utc", ascending=False).head(50),
                     width="stretch", hide_index=True)
    else:
        st.markdown(ui.estado_vazio("◌", "Sem execuções registradas",
                                    "O manifesto de execuções aparece após a primeira coleta."),
                    unsafe_allow_html=True)
    st.caption("Cada execução do GitHub Actions é persistida porque o runner é efêmero. "
               "Cron não é SLA. Estados calculados por cadência esperada de cada fonte.")

# --------------------------------------------------------------------------
# 8. Laboratório ML
# --------------------------------------------------------------------------
elif pagina == "Laboratório ML":
    st.markdown(ui.secao("Laboratório ML", "experimentos avaliados — baseline primeiro"),
                unsafe_allow_html=True)
    st.caption("Baseline primeiro. Modelo só entra se vencer baseline em backtest cronológico. "
               "Resultado negativo é publicado como resultado.")
    cor = tabela("correlacao_defasagem_longa")
    if cor.empty:
        cor = tabela("correlacao_defasagem")
    if cor.empty:
        st.markdown(ui.estado_vazio("◌", "Sem tabela de correlação",
                                    "Requer série mensal suficiente (CHIRPS ou arquivo longo)."),
                    unsafe_allow_html=True)
    else:
        cid_ok = cor[cor["n_suficiente"] == True]["cidade"].unique().tolist()  # noqa: E712
        if cid_ok:
            sel = st.selectbox("Cidade", cid_ok)
            d = cor[cor["cidade"] == sel].sort_values("lag")
            figc = px.bar(d, x="lag", y="r", color="r",
                          color_continuous_scale=[[0, "#4da3ff"], [0.5, "#1b4b6b"],
                                                  [1, "#ff5a2b"]])
            ui.layout_noc(figc, altura=300,
                          titulo=f"Correlação ENSO × chuva — {sel}",
                          subtitulo="r de Pearson por defasagem (meses) · exploração, não causalidade",
                          xaxis_title="Defasagem (meses)", yaxis_title="r")
            st.plotly_chart(figc, width="stretch")
            st.dataframe(d[["lag", "r", "n", "p"]].round(3), width="stretch", hide_index=True)
            st.caption("Correlação de Pearson com remoção da média mensal (sazonalidade). "
                       "Exploração; não é causalidade. Defasagem em meses (ENSO em t × clima em t+lag), "
                       "somente em meses consecutivos (lacuna não vira defasagem errada).")
        else:
            st.markdown(ui.estado_vazio("◌", "Nenhuma cidade com série mensal suficiente (n≥24)",
                                        "A série longa vem do CHIRPS v3.0 (1997–2026) e só usa "
                                        "meses consecutivos."), unsafe_allow_html=True)
    st.markdown(ui.secao("Modelos e métricas", "backtest cronológico sem vazamento de futuro"),
                unsafe_allow_html=True)
    resumo_ml = tabela("modelos_resumo")
    met = tabela("modelos_metricas")
    if resumo_ml.empty or met.empty:
        st.markdown(ui.estado_vazio("◌", "Nenhum modelo avaliado ainda",
                                    "Rode `python scripts/reconstruir.py` após a coleta CHIRPS."),
                    unsafe_allow_html=True)
    else:
        r0 = resumo_ml.iloc[0]
        k = st.columns(4)
        k[0].markdown(ui.kpi("Modelo", str(r0["modelo"]).replace("_", " "), texto=True,
                             contexto="experimento — não promovido a produto",
                             selo_html=ui.selo_status(str(r0["status"]), ui.COR["atencao"])),
                      unsafe_allow_html=True)
        k[1].markdown(ui.kpi("Baseline", str(r0["baseline"]).replace("_", " "), texto=True,
                             contexto="climatologia expansiva do treino"),
                      unsafe_allow_html=True)
        k[2].markdown(ui.kpi("MAE médio (baseline)", f"{r0['mae_medio_baseline']:.1f}",
                             unidade="mm", contexto="erro absoluto médio"),
                      unsafe_allow_html=True)
        k[3].markdown(ui.kpi("MAE médio (modelo)", f"{r0['mae_medio_modelo']:.1f}",
                             unidade="mm",
                             contexto=f"ganho {r0.get('ganho_mae_pct', 0):+.1f}% · "
                                      f"{r0['venceram']}/{r0['cidades']} cidades",
                             selo_html=ui.selo_status("MARGINAL", ui.COR["atencao"])),
                      unsafe_allow_html=True)
        figm = go.Figure()
        figm.add_trace(go.Bar(name="Baseline", x=["Baseline", "Modelo"],
                              y=[float(r0["mae_medio_baseline"]), float(r0["mae_medio_modelo"])],
                              marker_color=[ui.COR["frio"], ui.COR["quente"]],
                              text=[f"{float(r0['mae_medio_baseline']):.1f} mm",
                                    f"{float(r0['mae_medio_modelo']):.1f} mm"],
                              textposition="outside", textfont=dict(color="#e8f0fa"),
                              width=[0.5, 0.5],
                              hovertemplate="%{x} · MAE %{y:.1f} mm<extra></extra>"))
        ui.layout_noc(figm, altura=280,
                      titulo="Modelo vs baseline — MAE médio (mm)",
                      subtitulo="quanto menor, melhor · diferença de ~0,5% = marginal",
                      yaxis_title="MAE (mm)")
        figm.update_layout(showlegend=False,
                           yaxis=dict(range=[0, max(float(r0["mae_medio_baseline"]),
                                                    float(r0["mae_medio_modelo"])) * 1.18]))
        st.plotly_chart(figm, width="stretch")
        st.caption(f"Cidades que venceram o baseline: {r0['venceram']}/{r0['cidades']} · "
                   f"ganho médio de MAE: {r0.get('ganho_mae_pct', 0):+.1f}% · "
                   f"status: {r0['status']} · avaliado em {r0['data_avaliacao']}. "
                   "RONI usado = último já publicado na data de origem (defasagem real de publicação), "
                   "features padronizadas só no treino de cada origem, sem vazamento de futuro.")
        st.dataframe(met[["cidade", "n_treino", "n_teste", "mae_baseline", "mae_modelo",
                          "r2_baseline", "r2_modelo", "venceu_baseline", "status"]],
                     width="stretch", hide_index=True)
        st.markdown(ui.card(
            '<div class="noc-kpi-label">Limitação honesta</div>'
            '<div class="noc-kpi-ctx">Ganho marginal (~0,5% de MAE) e R² perto de zero: o modelo é '
            '<b>experimento</b>, NÃO promovido a produto. Só viraria produto se vencesse o baseline '
            'com margem clara. Resultado negativo é publicado como resultado. Sem vazamento de futuro: '
            'previsão de t+1 usa apenas o RONI já publicado no fim do mês t.</div>'),
            unsafe_allow_html=True)
    st.markdown(ui.secao("SPI-3/6/12 e anomalia mensal",
                         "CHIRPS v3.0, 1997–2026 — SPI Experimental"),
                unsafe_allow_html=True)
    spi = tabela("chuva_mensal_spi")
    if spi.empty:
        st.markdown(ui.estado_vazio("◌", "Sem série longa CHIRPS",
                                    "Rode `python scripts/coletar.py chirps`."),
                    unsafe_allow_html=True)
    else:
        cid_spi = st.selectbox("Cidade (SPI)", sorted(spi["cidade"].unique().tolist()), key="spi_cid")
        dspi = spi[spi["cidade"] == cid_spi].sort_values("referencia")
        fig = go.Figure()
        for col, nome, cor_l in (("spi3", "SPI-3", ui.COR["quente"]),
                                 ("spi6", "SPI-6", ui.COR["frio"]),
                                 ("spi12", "SPI-12", ui.COR["frio2"])):
            if col in dspi.columns:
                fig.add_trace(go.Scatter(x=dspi["referencia"], y=dspi[col], name=nome,
                                         line=dict(color=cor_l, width=1.6)))
        fig.add_hline(y=0, line_color="#868e96")
        fig.add_hline(y=-1, line_dash="dash", line_color=ui.COR["quente"])
        ui.layout_noc(fig, altura=380,
                      titulo="SPI Experimental — seca meteorológica",
                      subtitulo="Gamma por mês final, Normal(0,1) · linha tracejada = −1 (seca moderada)",
                      xaxis_title="Mês", yaxis_title="SPI")
        st.plotly_chart(fig, width="stretch")
        u = dspi.iloc[-1]
        st.caption(f"Último mês {u['referencia']}: chuva {u['chuva_mensal_mm']:.1f} mm · "
                   f"anomalia {u['anomalia_mm']:+.1f} mm ({u['anomalia_pct']:+.0f}% vs 1991–2020) · "
                   f"SPI-3 {u['spi3']:+.2f} · SPI-6 {u['spi6']:+.2f} · SPI-12 {u['spi12']:+.2f}. "
                   "SPI < −1 indica seca moderada; é índice EXPERIMENTAL (Gamma ajustada por mês final do acumulado, "
                   "amostra mínima de 20 anos por mês) — ainda NÃO validado contra o produto do CHC.")
        st.dataframe(dspi.tail(12)[["referencia", "chuva_mensal_mm", "climatologia_1991_2020",
                                     "anomalia_mm", "spi3", "spi6", "spi12"]].round(1),
                     width="stretch", hide_index=True)
        st.caption("Climatologia por escala: a anomalia de 3/6/12 meses usa a climatologia do "
                   "ACUMULADO do mesmo mês final (colunas climatologia_3m/6m/12m), nunca a mensal "
                   "multiplicada. Janelas sem base histórica suficiente ficam vazias.")

# --------------------------------------------------------------------------
# 9. Metodologia e fontes
# --------------------------------------------------------------------------
elif pagina == "Metodologia e fontes":
    st.markdown(ui.secao("Metodologia e fontes", "como cada número é calculado e de onde vem"),
                unsafe_allow_html=True)
    st.markdown("""
**Pulso El Niño** é um observatório público e experimental. Cada número tem fonte, data,
método e estado de saúde da coleta.

### Fontes (ver docs/fontes.md para o registro completo)
| Fonte | Uso | Tipo de dado | Licença |
|---|---|---|---|
| NOAA/CPC | RONI, ONI, semanal Niño | índice oficial | domínio público |
| Open-Meteo | chuva/temperatura (15 cidades) | reanálise ERA5 + modelo | CC BY 4.0 |
| ONS Dados Abertos | EAR/ENA por subsistema | observação operacional | CC-BY |
| INPE Queimadas | focos de calor (só dias completos) | satélite (pixel quente) | atribuição INPE |
| CHIRPS v3.0 (UCSB) | chuva mensal longa (SPI Experimental) | satélite + estações | CC BY 4.0 |

### Métodos
- **Classificação ENSO:** limiar ±0,5 °C por 5 sobreposições consecutivas (regra NOAA).
- **Anomalia:** valor − climatologia do mês do ano (sazonalidade sempre considerada).
- **Z robusto:** (x − mediana) / (1,4826 × MAD); MAD zero → não calculado.
- **Percentil histórico:** empírico, local, por estação do ano.
- **SPI-3/6/12 (experimental):** CHIRPS v3.0 (1997–2026), Gamma de 2 parâmetros ajustada
  SEPARADAMENTE por mês final do acumulado, amostra mínima de 20 anos por mês, correção de
  Thom para zeros. **Não validado contra o produto do CHC** → tratado como índice
  SPI Experimental, não oficial.
- **Correlação com defasagem:** Pearson com remoção da média mensal, só em meses
  consecutivos; exploração, não causalidade.
- **ML:** backtest rolling-origin; RONI usado = último já publicado na data de origem
  (defasagem real de publicação), features padronizadas no treino, baseline = climatologia
  1991–2020. Resultado atual: ganho marginal (~0,5% MAE) → experimento, não promovido.
- **Índice experimental:** média ponderada de componentes normalizados 0–100, cobertura ≥ 80%
  e essenciais presentes; senão "dados insuficientes". Faixas heurísticas, não oficiais.

### Limites
- Projeto experimental de portfólio. **Não é alerta oficial.**
- Correlação não demonstra causalidade.
- EAR/ENA não medem apagão. Foco de calor não é incêndio confirmado.
- Cidades-sentinela não representam a região inteira.
- Dados da NOAA são revisáveis; revisões são preservadas no bruto (hash + manifesto).
- Sistema funciona sem LLM e sem chave.
""")
    st.caption("Órgãos oficiais: NOAA/CPC · CPTEC/INPE · INMET · CEMADEN · Defesa Civil · ONS")
    rodape()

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
| INPE Queimadas | focos de calor (só dias completos) | satélite (pixel quente) | atribuição INPE |
| CHIRPS v3.0 (UCSB) | chuva mensal longa (SPI Experimental) | satélite + estações | CC BY 4.0 |

### Métodos
- **Classificação ENSO:** limiar ±0,5 °C por 5 sobreposições consecutivas (regra NOAA).
- **Anomalia:** valor − climatologia do mês do ano (sazonalidade sempre considerada).
- **Z robusto:** (x − mediana) / (1,4826 × MAD); MAD zero → não calculado.
- **Percentil histórico:** empírico, local, por estação do ano.
- **SPI-3/6/12 (experimental):** CHIRPS v3.0 (1997–2026), Gamma de 2 parâmetros ajustada
  SEPARADAMENTE por mês final do acumulado, amostra mínima de 20 anos por mês, correção de
  Thom para zeros. **Não validado contra o produto do CHC** → tratado como índice
  SPI Experimental, não oficial.
- **Correlação com defasagem:** Pearson com remoção da média mensal, só em meses
  consecutivos; exploração, não causalidade.
- **ML:** backtest rolling-origin; RONI usado = último já publicado na data de origem
  (defasagem real de publicação), features padronizadas no treino, baseline = climatologia
  1991–2020. Resultado atual: ganho marginal (~0,5% MAE) → experimento, não promovido.
- **Índice experimental:** média ponderada de componentes normalizados 0–100, cobertura ≥ 80%
  e essenciais presentes; senão "dados insuficientes". Faixas heurísticas, não oficiais.

### Limites
- Projeto experimental de portfólio. **Não é alerta oficial.**
- Correlação não demonstra causalidade.
- EAR/ENA não medem apagão. Foco de calor não é incêndio confirmado.
- Cidades-sentinela não representam a região inteira.
- Dados da NOAA são revisáveis; revisões são preservadas no bruto (hash + manifesto).
- Sistema funciona sem LLM e sem chave.
""")
    st.caption("Órgãos oficiais: NOAA/CPC · CPTEC/INPE · INMET · CEMADEN · Defesa Civil · ONS")
