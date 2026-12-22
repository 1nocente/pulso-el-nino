"""INMET — feed RSS oficial de avisos meteorológicos.

Fonte: https://apiprevmet3.inmet.gov.br/avisos/rss (XML RSS 2.0, domínio público).
O feed traz **avisos vigentes e recentes** da América do Sul. Cada `<item>` tem
`title` ("Aviso de Tempestade. Severidade Grau: Perigo"), `link` e um `description`
em CDATA com uma tabela HTML (Status, Evento, Severidade, Início, Fim, Descrição,
Área, Link Gráfico).

Regras deste módulo:
- O texto (descrição, áreas, severidade, orientações) é reproduzido **como veio da
  fonte** — não criamos nem editamos alerta.
- `inicio_utc`/`fim_utc` são os horários de início e fim **do aviso**, no fuso
  informado pela fonte (o feed usa UTC; a página do INMET mostra o mesmo aviso em
  horário local). Guardamos em UTC ISO e exibimos em hora de Brasília na UI.
- `vigente` é derivado: `inicio_utc <= agora < fim_utc`. A expiração é testável
  sem relógio: `esta_vigente(aviso, agora)`.
- O feed não é um serviço de alerta em tempo real garantido: é o canal oficial
  publicado pelo INMET. Cache curto (2–5 min) na UI; coleta a cada ciclo do workflow.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone

URL_RSS = "https://apiprevmet3.inmet.gov.br/avisos/rss"

# Severidades originais do INMET (não renomear):
SEVERIDADES = ("Perigo Potencial", "Perigo", "Grande Perigo")

# Cor por severidade — mesma paleta de risco do app (BAIXO/MODERADO/ELEVADO/MUITO ELEVADO)
COR_SEVERIDADE = {
    "Perigo Potencial": "#f08c00",   # MODERADO
    "Perigo": "#e8590c",             # ELEVADO
    "Grande Perigo": "#c92a2a",      # MUITO ELEVADO
}

_CAMPO = re.compile(
    r"<th[^>]*>(?P<chave>[^<]+)</th>\s*<td[^>]*>(?P<valor>.*?)</td>", re.S | re.I)


def _limpar(valor: str) -> str:
    """Remove tags HTML do valor e normaliza espaços; mantém o texto original."""
    texto = re.sub(r"<[^>]+>", "", valor)
    texto = html.unescape(texto)
    return re.sub(r"\s+", " ", texto).strip()


def _data_fonte(valor: str) -> str | None:
    """'2026-12-22 09:00:00.0' -> '2026-12-22T09:00:00Z' (UTC, como no feed)."""
    valor = _limpar(valor)
    if not valor:
        return None
    valor = valor.split(".")[0]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"):
        try:
            d = datetime.strptime(valor, fmt)
            return d.replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            continue
    return None


def _parse_data_iso(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def esta_vigente(aviso: dict, agora: datetime | None = None) -> bool:
    """Aviso vigente = já começou e ainda não terminou (fim exclusivo).

    Se as datas faltarem, o aviso não é considerado vigente (dado insuficiente).
    """
    agora = agora or datetime.now(timezone.utc)
    ini = _parse_data_iso(aviso.get("inicio_utc"))
    fim = _parse_data_iso(aviso.get("fim_utc"))
    if ini is None or fim is None:
        return False
    return ini <= agora < fim


def marcar_vigencia(avisos: list[dict], agora: datetime | None = None) -> list[dict]:
    """Acrescenta `vigente` (bool) e `expirado` (bool) a cada aviso."""
    agora = agora or datetime.now(timezone.utc)
    for a in avisos:
        a["vigente"] = esta_vigente(a, agora)
        a["expirado"] = not a["vigente"]
    return avisos


def parsear_rss(conteudo: bytes, coletado_em_utc: str | None = None) -> list[dict]:
    """Converte o RSS do INMET em lista de avisos (dicts).

    Campos: id, titulo, evento, severidade, status_fonte, inicio_utc, fim_utc,
    descricao, areas, link, link_grafico, pub_date, coletado_em_utc.
    Levanta ValueError se o XML não tiver a estrutura esperada.
    """
    texto = conteudo.decode("utf-8", errors="replace") if isinstance(conteudo, bytes) else conteudo
    itens = re.findall(r"<item>(.*?)</item>", texto, re.S | re.I)
    if not itens:
        if "<rss" not in texto.lower():
            raise ValueError("conteúdo não parece ser um RSS do INMET")
        return []  # feed válido, sem avisos
    saida = []
    for it in itens:
        titulo = _limpar((re.search(r"<title>(.*?)</title>", it, re.S) or [None, ""])[1])
        link = _limpar((re.search(r"<link>(.*?)</link>", it, re.S) or [None, ""])[1])
        desc_raw = (re.search(r"<description>(.*?)</description>", it, re.S) or [None, ""])[1]
        desc_raw = re.sub(r"^<!\[CDATA\[(.*?)\]\]>$", r"\1", desc_raw.strip(), flags=re.S)
        campos = {m.group("chave").strip(): m.group("valor") for m in _CAMPO.finditer(desc_raw)}
        guid = _limpar((re.search(r"<guid>(.*?)</guid>", it, re.S) or [None, ""])[1])
        pub = _limpar((re.search(r"<pubDate>(.*?)</pubDate>", it, re.S) or [None, ""])[1])
        evento = _limpar(campos.get("Evento", ""))
        severidade = _limpar(campos.get("Severidade", ""))
        if not severidade:
            m = re.search(r"Severidade Grau:\s*(.+)$", titulo)
            severidade = m.group(1).strip() if m else ""
        areas = _limpar(campos.get("Área", ""))
        areas = re.sub(r"^Aviso para as [Áá]reas:\s*", "", areas, flags=re.I)
        link_graf = _limpar(campos.get("Link Gráfico", "")) or link
        aviso = {
            "id": guid or link or f"{evento}:{campos.get('Início', '')}",
            "titulo": titulo,
            "evento": evento,
            "severidade": severidade,
            "status_fonte": _limpar(campos.get("Status", "")),
            "inicio_utc": _data_fonte(campos.get("Início", "")),
            "fim_utc": _data_fonte(campos.get("Fim", "")),
            "descricao": _limpar(campos.get("Descrição", "")),
            "areas": areas,
            "link": link,
            "link_grafico": link_graf,
            "pub_date": pub,
            "coletado_em_utc": coletado_em_utc,
        }
        saida.append(aviso)
    return saida


def resumo_por_severidade(avisos: list[dict], apenas_vigentes: bool = True) -> dict:
    """Contagem por severidade original (para o cabeçalho da página)."""
    cont = {s: 0 for s in SEVERIDADES}
    for a in avisos:
        if apenas_vigentes and not a.get("vigente", False):
            continue
        sev = a.get("severidade", "")
        cont[sev] = cont.get(sev, 0) + 1
    return cont
