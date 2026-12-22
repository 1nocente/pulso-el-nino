"""Sistema visual do Pulso El Niño — um único módulo de estilos e componentes.

Identidade derivada do banner (docs/assets/banner.webp): azul-marinho escuro,
laranja/vermelho de calor (El Niño), ciano de monitoramento (NOC), verde para
"ok/atualizado", âmbar para atenção, vermelho para crítico.

Aqui ficam: a paleta (tokens), o CSS único da aplicação, o tema dos gráficos
Plotly, o cabeçalho de produto e os componentes reutilizáveis (card de KPI,
selo de status, card de seção, estado vazio). Nenhum cálculo de negócio mora
aqui — é só moldura visual sobre os mesmos números já calculados.
"""

from __future__ import annotations

import base64
from pathlib import Path

# ---------------------------------------------------------------------------
# Tokens de cor (paleta única — banner + semáforo NOC)
# ---------------------------------------------------------------------------
COR = {
    "fundo": "#07111f",        # azul-marinho muito escuro (fundo do app)
    "fundo2": "#0b1b2e",       # fundo alternativo / faixa
    "superficie": "#0f1e33",   # card
    "superficie2": "#13263f",  # card em destaque / hover
    "borda": "#1d3350",        # borda sutil
    "borda_forte": "#2a4a70",
    "texto": "#e8f0fa",        # texto principal
    "texto2": "#9fb3c8",       # texto secundário (azul-acinzentado legível)
    "texto3": "#6b8299",       # legenda/rodapé
    "quente": "#ff5a2b",       # laranja El Niño / calor
    "quente2": "#ff8a3d",      # laranja claro
    "quente_escuro": "#7a2410",
    "frio": "#35c8ff",         # ciano de monitoramento
    "frio2": "#4da3ff",        # azul informação
    "frio_escuro": "#0d3b57",
    "ok": "#3ddc97",           # verde ok/atualizado
    "atencao": "#ffb020",      # âmbar atenção
    "critico": "#ff4d5e",      # vermelho crítico/desatualizado
    "neutro": "#8a9bb0",
}

# Paleta semântica de status (mesmo significado em todo o app)
COR_ESTADO = {"SAUDAVEL": COR["ok"], "ATRASADO": COR["atencao"], "DEGRADADO": COR["critico"],
              "INDISPONIVEL": COR["critico"], "DESCONHECIDO": COR["neutro"]}
COR_FASE = {"EL_NINO": COR["quente"], "LA_NINA": COR["frio2"], "NEUTRO": COR["neutro"],
            "DESCONHECIDO": COR["neutro"]}
COR_RISCO = {"BAIXO": COR["ok"], "MODERADO": COR["atencao"], "ELEVADO": COR["quente"],
             "MUITO ELEVADO": COR["critico"], "MUITO_ELEVADO": COR["critico"],
             "DADOS_INSUFICIENTES": COR["neutro"], "DADOS INSUFICIENTES": COR["neutro"]}
COR_FRESCOR = {"AO_VIVO": COR["ok"], "CACHE": COR["ok"], "DESATUALIZADO": COR["atencao"],
               "FALLBACK": COR["atencao"], "SEM_DADO": COR["neutro"]}
COR_SEVERIDADE = {"Perigo Potencial": COR["atencao"], "Perigo": COR["quente"],
                  "Grande Perigo": COR["critico"]}

# Ícone discreto (sem emoji decorativo; só para escanear)
ICONE_PAGINA = {
    "Visão geral": "◉", "Brasil agora": "◈", "Monitor ENSO": "〰", "Monitor Brasil": "▦",
    "Inteligência ambiental": "◍", "Energia": "⚡", "Centro de incidentes": "⚠",
    "Observabilidade dos dados": "◎", "Laboratório ML": "⌁", "Metodologia e fontes": "§",
}

# ---------------------------------------------------------------------------
# CSS único da aplicação (nada de CSS espalhado pelas páginas)
# ---------------------------------------------------------------------------
CSS = """
<style>
:root{
  --fundo:#07111f; --fundo2:#0b1b2e; --sup:#0f1e33; --sup2:#13263f;
  --borda:#1d3350; --borda-forte:#2a4a70;
  --tx:#e8f0fa; --tx2:#9fb3c8; --tx3:#6b8299;
  --quente:#ff5a2b; --quente2:#ff8a3d; --frio:#35c8ff; --frio2:#4da3ff;
  --ok:#3ddc97; --atencao:#ffb020; --critico:#ff4d5e; --neutro:#8a9bb0;
}
.stApp{
  background:
    radial-gradient(1200px 500px at 85% -8%, rgba(53,200,255,.10), transparent 60%),
    radial-gradient(900px 420px at 8% 0%, rgba(255,90,43,.10), transparent 62%),
    var(--fundo);
  color:var(--tx);
}
.stApp, .stApp p, .stApp li, .stApp span, .stApp label{color:var(--tx);}
h1,h2,h3,h4{color:var(--tx); letter-spacing:-.01em;}
h1{font-weight:800;}
h2{font-weight:700; margin-top:.6rem;}
h3{font-weight:650;}
.block-container{padding-top:1.4rem; padding-bottom:3rem; max-width:1320px;}

/* ---------- Cabeçalho de produto ---------- */
.noc-hero.pulso-hero{
  position:relative; overflow:hidden; border-radius:18px; border:1px solid var(--borda);
  background:linear-gradient(180deg,#0a1830 0%, #07111f 100%);
  box-shadow:0 18px 50px rgba(0,0,0,.45);
  margin-bottom:1.1rem;
}
.noc-hero.pulso-hero .noc-hero-img{display:block; width:100%; height:270px; object-fit:cover; object-position:100% 58%; opacity:.95;}
.noc-hero.pulso-hero .noc-hero-img-mobile{display:none;}
.noc-hero.pulso-hero .noc-hero-overlay{
  position:absolute; inset:0;
  background:linear-gradient(90deg, rgba(6,14,26,.99) 0%, rgba(6,14,26,.97) 40%, rgba(6,14,26,.90) 56%, rgba(6,14,26,.42) 74%, rgba(6,14,26,.08) 100%);
}
.noc-hero.pulso-hero .noc-hero-body{position:absolute; inset:0; display:flex; flex-direction:column; justify-content:center;
  padding:20px 26px; gap:6px; max-width:52%;}

.noc-hero-kicker{font-size:.68rem; letter-spacing:.18em; text-transform:uppercase; color:var(--frio);
  font-weight:700;}
.noc-hero-title{font-size:2.4rem; line-height:1.0; font-weight:800; margin:0; color:#fff;
  text-shadow:0 2px 24px rgba(0,0,0,.85); letter-spacing:-.02em;}
.noc-hero-title em{font-style:normal; color:var(--quente2);}
.noc-hero-sub{font-size:.82rem; color:#cfe0f2; max-width:340px; margin:0; line-height:1.4;
  text-shadow:0 1px 12px rgba(0,0,0,.8);}
.noc-hero-meta{display:flex; gap:8px; flex-wrap:wrap; margin-top:6px; align-items:center;}
.noc-hero-nota{font-size:.72rem; color:#b8c9dc; max-width:620px;}

/* ---------- Selos / badges ---------- */
.badge{
  display:inline-flex; align-items:center; gap:5px; padding:3px 10px; border-radius:999px;
  font-size:.7rem; font-weight:700; letter-spacing:.02em; color:#fff; white-space:nowrap;
  border:1px solid rgba(255,255,255,.14);
}
.badge-soft{background:transparent; border:1px solid var(--borda-forte); color:var(--tx2);}

/* ---------- Cards ---------- */
.noc-card{
  background:linear-gradient(180deg, var(--sup) 0%, #0c1a2d 100%);
  border:1px solid var(--borda); border-radius:14px; padding:16px 18px; height:100%;
  box-shadow:0 8px 24px rgba(0,0,0,.28);
}
.noc-card-accent{position:relative; overflow:hidden;}
.noc-card-accent::before{content:""; position:absolute; left:0; top:0; bottom:0; width:3px;
  background:linear-gradient(180deg, var(--quente), var(--frio));}
.noc-kpi-label{font-size:.66rem; letter-spacing:.14em; text-transform:uppercase; color:var(--tx3);
  font-weight:700; margin-bottom:4px;}
.noc-kpi-value{font-size:2.15rem; line-height:1.05; font-weight:800; color:#fff; letter-spacing:-.02em;
  overflow-wrap:anywhere;}
.noc-kpi-value.txt{font-size:.95rem; line-height:1.2; font-weight:700; letter-spacing:0; word-break:break-word;}
.noc-kpi-value small{font-size:1rem; font-weight:600; color:var(--tx2); margin-left:3px;}
.noc-kpi-ctx{font-size:.78rem; color:var(--tx2); margin-top:6px;}
.noc-kpi-foot{display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin-top:8px;}

/* ---------- Cabeçalho de seção ---------- */
.noc-section{display:flex; align-items:baseline; gap:10px; margin:1.5rem 0 .55rem;}
.noc-section h3{margin:0; font-size:1.05rem; font-weight:700;}
.noc-section .noc-section-sub{font-size:.8rem; color:var(--tx3);}
.noc-rule{height:1px; background:linear-gradient(90deg, var(--borda-forte), transparent);
  margin:.25rem 0 1rem;}

/* ---------- Estado vazio / aviso ---------- */
.noc-empty{
  display:flex; gap:14px; align-items:flex-start; background:var(--sup); border:1px dashed var(--borda-forte);
  border-radius:14px; padding:16px 18px; color:var(--tx2);
}
.noc-empty .noc-empty-ico{font-size:1.2rem; color:var(--frio); line-height:1.2;}
.noc-empty b{color:var(--tx);}
.noc-empty small{display:block; margin-top:4px; color:var(--tx3);}
.aviso{
  background:linear-gradient(90deg, rgba(255,176,32,.12), rgba(255,90,43,.06));
  border:1px solid rgba(255,176,32,.45); color:#ffdfae; padding:10px 14px;
  border-radius:10px; font-size:.8rem; line-height:1.45;
}
.aviso b{color:#ffd08a;}

/* ---------- Tabelas ---------- */
[data-testid="stDataFrame"]{border:1px solid var(--borda); border-radius:12px; overflow:hidden;}
[data-testid="stDataFrame"] *{font-variant-numeric:tabular-nums;}

/* ---------- Sidebar como navegação de produto ---------- */
section[data-testid="stSidebar"]{
  background:linear-gradient(180deg,#0a1830 0%, #07111f 100%);
  border-right:1px solid var(--borda);
}
section[data-testid="stSidebar"] .stRadio > div{gap:2px;}
section[data-testid="stSidebar"] .stRadio label{
  padding:7px 10px; border-radius:9px; border:1px solid transparent;
  font-size:.86rem; color:var(--tx2); transition:background .12s ease;
}
section[data-testid="stSidebar"] .stRadio label:hover{background:var(--sup); color:var(--tx);}
section[data-testid="stSidebar"] .stRadio input:checked + div{color:#fff;}
section[data-testid="stSidebar"] .stRadio label:has(input:checked){
  background:linear-gradient(90deg, rgba(255,90,43,.18), rgba(53,200,255,.08));
  border-color:var(--borda-forte);
}
.noc-side-brand{display:flex; align-items:center; gap:10px; padding:2px 0 4px;}
.noc-side-brand .dot{width:10px; height:10px; border-radius:50%; background:var(--quente);
  box-shadow:0 0 12px var(--quente);}
.noc-side-brand .name{font-weight:800; font-size:1.02rem; letter-spacing:-.01em; color:#fff;}
.noc-side-brand .tag{font-size:.66rem; color:var(--tx3); letter-spacing:.08em; text-transform:uppercase;}
.noc-side-foot{font-size:.72rem; color:var(--tx3); line-height:1.6;}
.noc-side-foot a{color:var(--frio); text-decoration:none;}
.noc-side-foot a:hover{text-decoration:underline;}

/* ---------- Alerta INMET (card) ---------- */
.noc-alert{background:var(--sup); border:1px solid var(--borda); border-left:3px solid var(--quente);
  border-radius:12px; padding:12px 14px; margin:6px 0;}
.noc-alert .noc-alert-h{display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-bottom:4px;}
.noc-alert .noc-alert-t{font-weight:700; color:#fff; font-size:.95rem;}
.noc-alert .noc-alert-d{font-size:.84rem; color:var(--tx2); line-height:1.5;}
.noc-alert .noc-alert-m{font-size:.72rem; color:var(--tx3); margin-top:6px;}

/* ---------- Semáforo de fontes ---------- */
.noc-light{display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px;}
.noc-src-row{display:flex; align-items:center; justify-content:space-between; gap:8px;
  padding:7px 10px; border-radius:9px; background:var(--sup); border:1px solid var(--borda);
  margin-bottom:5px; font-size:.8rem;}
.noc-src-row .n{color:var(--tx); font-weight:600;}
.noc-src-row .d{color:var(--tx3); font-size:.7rem;}

/* ---------- Atalhos ---------- */
.noc-shortcut{display:block; text-decoration:none; background:var(--sup); border:1px solid var(--borda);
  border-radius:12px; padding:12px 14px; height:100%;}
.noc-shortcut:hover{border-color:var(--borda-forte); background:var(--sup2);}
.noc-shortcut .t{font-weight:700; color:#fff; font-size:.9rem;}
.noc-shortcut .d{font-size:.74rem; color:var(--tx3); margin-top:2px;}

/* ---------- Rodapé ---------- */
.rodape{color:var(--tx3); font-size:.72rem; line-height:1.6; border-top:1px solid var(--borda);
  margin-top:2rem; padding-top:.8rem;}
.rodape a{color:var(--frio);}

/* ---------- Tabs (Streamlit) ---------- */
.stTabs [data-baseweb="tab-list"]{gap:4px; border-bottom:1px solid var(--borda);}
.stTabs [data-baseweb="tab"]{background:transparent; border-radius:9px 9px 0 0; padding:8px 14px;
  color:var(--tx2); font-weight:600; font-size:.85rem;}
.stTabs [aria-selected="true"]{color:#fff; background:linear-gradient(180deg, rgba(255,90,43,.16), transparent);
  border-bottom:2px solid var(--quente);}
.stTabs [data-baseweb="tab-highlight"]{background:var(--quente);}

/* ---------- Inputs ---------- */
[data-baseweb="select"] > div, .stTextInput input, .stNumberInput input{
  background:var(--sup) !important; border-color:var(--borda) !important; border-radius:9px !important;
}
.stSelectbox label, .stTextInput label, .stNumberInput label{color:var(--tx2); font-size:.78rem;}

/* ---------- Responsivo (celular) ---------- */
@media (max-width: 820px){
  .block-container{padding-left:.8rem; padding-right:.8rem; padding-top:.9rem;}
  .noc-hero.pulso-hero .noc-hero-img{display:none;}
  .noc-hero.pulso-hero .noc-hero-img-mobile{display:block; width:100%; height:230px; object-fit:cover;
    object-position:50% 50%; opacity:.95;}
  .noc-hero.pulso-hero .noc-hero-body{position:relative; padding:16px 16px 18px; max-width:100%;
    background:linear-gradient(180deg, rgba(7,17,31,.55), #07111f 70%);}
  .noc-hero.pulso-hero .noc-hero-overlay{background:linear-gradient(180deg, rgba(6,14,26,.9) 0%, rgba(6,14,26,.82) 60%, rgba(6,14,26,.6) 100%);}
  .noc-hero-title{font-size:1.5rem;}
  .noc-hero-sub{font-size:.78rem;}
  .noc-hero-nota{display:none;}
  .noc-kpi-value{font-size:1.75rem;}
  .noc-section h3{font-size:.98rem;}
}
</style>
"""


def css() -> str:
    # cache-busting: o Streamlit injeta o CSS em <style> e o navegador pode
    # reaproveitar a versão antiga entre deploys; o marcador força a troca.
    return CSS.replace("<style>", f"<style id=\"pulso-css-{VERSION}\">", 1)


VERSION = "9"


# ---------------------------------------------------------------------------
# Tema Plotly (transparente, grade discreta, fontes legíveis)
# ---------------------------------------------------------------------------
PLOTLY_FONT = "Inter, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"


def layout_noc(fig, *, titulo: str | None = None, subtitulo: str | None = None,
               altura: int = 380, **kwargs) -> None:
    """Aplica o tema NOC a qualquer figura Plotly (mutando `fig`)."""
    titulo_html = ""
    if titulo:
        titulo_html = f"<span style='color:#e8f0fa;font-size:15px;font-weight:700'>{titulo}</span>"
        if subtitulo:
            titulo_html += ("<br><span style='color:#8fa6bd;font-size:11.5px;font-weight:400'>"
                            f"{subtitulo}</span>")
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=PLOTLY_FONT, color="#c8d8ea", size=12),
        title=dict(text=titulo_html, x=0, xanchor="left", y=0.96, yanchor="top",
                   font=dict(size=15, color="#e8f0fa")) if titulo else None,
        margin=dict(l=8, r=8, t=70 if titulo else 24, b=8),
        height=altura,
        colorway=["#ff5a2b", "#35c8ff", "#ffb020", "#3ddc97", "#4da3ff", "#ff4d5e", "#8a9bb0"],
        legend=dict(bgcolor="rgba(0,0,0,0)", bordercolor="rgba(0,0,0,0)",
                    font=dict(color="#9fb3c8", size=11)),
        hoverlabel=dict(bgcolor="#0f1e33", bordercolor="#2a4a70",
                        font=dict(color="#e8f0fa", size=12)),
        xaxis=dict(gridcolor="rgba(45,74,112,.35)", zerolinecolor="rgba(45,74,112,.6)",
                   linecolor="rgba(45,74,112,.8)", tickfont=dict(color="#8fa6bd", size=11),
                   title_font=dict(color="#8fa6bd", size=11)),
        yaxis=dict(gridcolor="rgba(45,74,112,.35)", zerolinecolor="rgba(45,74,112,.6)",
                   linecolor="rgba(45,74,112,.8)", tickfont=dict(color="#8fa6bd", size=11),
                   title_font=dict(color="#8fa6bd", size=11)),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Componentes HTML (strings — usados com st.markdown(..., unsafe_allow_html=True))
# ---------------------------------------------------------------------------
def _esc(t) -> str:
    return (str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def selo(texto: str, cor: str, *, icone: str | None = None) -> str:
    """Selo visual (badge) com texto + cor — cor nunca é o único sinal."""
    ico = f"<span aria-hidden='true'>{icone}</span>" if icone else ""
    return f'<span class="badge" style="background:{cor}">{ico}{_esc(texto)}</span>'


def selo_status(estado: str, cor: str) -> str:
    """Selo de status com ícone conforme o estado (ok / atenção / crítico)."""
    e = str(estado).upper()
    if e in ("SAUDAVEL", "AO_VIVO", "CACHE", "BAIXO", "ATUALIZADO"):
        ico = "●"
    elif e in ("ATRASADO", "DESATUALIZADO", "FALLBACK", "MODERADO", "ELEVADO"):
        ico = "◐"
    elif e in ("DEGRADADO", "INDISPONIVEL", "MUITO ELEVADO", "CRITICO", "CRÍTICO"):
        ico = "▲"
    else:
        ico = "○"
    return selo(str(estado).replace("_", " "), cor, icone=ico)


def kpi(rotulo: str, valor: str, *, unidade: str = "", contexto: str = "",
        selo_html: str = "", cor: str | None = None, accent: bool = True,
        texto: bool = False) -> str:
    """Card de KPI: rótulo em caixa alta, valor grande, unidade, contexto e selo."""
    borda = f" style=\"border-color:{cor}\"" if cor else ""
    acc = " noc-card-accent" if accent else ""
    un = f"<small>{_esc(unidade)}</small>" if unidade else ""
    ctx = f'<div class="noc-kpi-ctx">{_esc(contexto)}</div>' if contexto else ""
    foot = f'<div class="noc-kpi-foot">{selo_html}</div>' if selo_html else ""
    cls = "noc-kpi-value txt" if texto else "noc-kpi-value"
    return (f'<div class="noc-card{acc}"{borda}>'
            f'<div class="noc-kpi-label">{_esc(rotulo)}</div>'
            f'<div class="{cls}">{_esc(valor)}{un}</div>'
            f'{ctx}{foot}</div>')


def card(html: str, *, accent: bool = False) -> str:
    return f'<div class="noc-card{" noc-card-accent" if accent else ""}">{html}</div>'


def secao(titulo: str, subtitulo: str = "") -> None:
    """Cabeçalho de seção com respiro (usa st.markdown do app)."""
    sub = f'<span class="noc-section-sub">{_esc(subtitulo)}</span>' if subtitulo else ""
    return (f'<div class="noc-section"><h3>{_esc(titulo)}</h3>{sub}</div>'
            '<div class="noc-rule"></div>')


def estado_vazio(icone: str, titulo: str, explicacao: str, nota: str = "") -> str:
    """Card de estado vazio/erro: ícone + explicação + o que aquilo significa."""
    nota_html = f"<small>{_esc(nota)}</small>" if nota else ""
    return (f'<div class="noc-empty"><div class="noc-empty-ico">{icone}</div>'
            f'<div><b>{_esc(titulo)}</b><br>{_esc(explicacao)}{nota_html}</div></div>')


def banner_data_uri() -> str:
    """Banner (WebP otimizado) embutido em base64 — não depende de rede."""
    p = Path(__file__).resolve().parents[2] / "docs" / "assets" / "banner_dashboard.webp"
    if not p.exists():
        return ""
    return "data:image/webp;base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def banner_mapa_data_uri() -> str:
    """Recorte do banner só com o mapa do Brasil, sem nenhum texto da imagem.

    Usado no celular: o título já está escrito em HTML, então a imagem de fundo
    não pode repetir (nem deixar aparecer pedaço de) o texto do banner.
    """
    p = Path(__file__).resolve().parents[2] / "docs" / "assets" / "banner_mapa.webp"
    if not p.exists():
        return banner_data_uri()
    return "data:image/webp;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
