"""Índice experimental explicável por setor (0–100), versionado e com motivos.

NÃO é probabilidade de enchente, incêndio ou apagão. É um indicador heurístico
descritivo de "quão adversas" estão as condições observadas para cada setor.
Faixas de cor são heurísticas, não oficiais. Só é calculado com cobertura de
peso ≥ 80% e os componentes essenciais presentes; abaixo disso devolve
"dados insuficientes" (nunca verde).

Especificação completa em docs/metodologia.md (seção "Índice experimental").
"""

from __future__ import annotations

from dataclasses import dataclass, field

VERSAO = "indice-v1"

# Faixas heurísticas (0–100)
FAIXAS = [(0, 25, "BAIXO"), (25, 50, "MODERADO"), (50, 75, "ELEVADO"), (75, 101, "MUITO_ELEVADO")]


def nivel(score: float) -> str:
    for lo, hi, nome in FAIXAS:
        if lo <= score < hi:
            return nome
    return "DESCONHECIDO"


@dataclass(frozen=True)
class Componente:
    nome: str
    peso: float
    essencial: bool
    direcao: str  # "alta_adversa" ou "baixa_adversa"
    descricao: str


# Especificação dos componentes por setor. Pesos heurísticos explícitos (somam 1.0).
ESPECIFICACAO: dict[str, list[Componente]] = {
    "seca_calor_fogo": [
        Componente("chuva_30d_percentil", 0.40, True, "baixa_adversa",
                   "Chuva acumulada em 30 dias vs. histórico do mês (percentil invertido)."),
        Componente("dias_quentes_p95", 0.30, False, "alta_adversa",
                   "Dias com temperatura máxima acima do percentil 95 local do mês."),
        Componente("focos_fogo_relativos", 0.30, False, "alta_adversa",
                   "Focos de calor no estado vs. distribuição histórica recente."),
    ],
    "chuva_intensa": [
        Componente("chuva_diaria_p99", 0.60, True, "alta_adversa",
                   "Dias com chuva acima do percentil 99 histórico local do mês."),
        Componente("chuva_7d_percentil", 0.40, False, "alta_adversa",
                   "Chuva acumulada em 7 dias vs. histórico do mês (percentil)."),
    ],
    "hidroenergia": [
        Componente("ear_percentual_baixo", 0.50, True, "baixa_adversa",
                   "Energia Armazenada (EAR) do subsistema, quanto menor, mais adverso."),
        Componente("ena_pct_mlt_baixo", 0.50, False, "baixa_adversa",
                   "Energia Natural Afluente (ENA) em % da MLT, quanto menor, mais adverso."),
    ],
}

COBERTURA_MINIMA = 0.80


def normalizar(valor: float, lo: float, hi: float, direcao: str) -> float:
    """Escala linear 0–100. Para 'baixa_adversa', valor baixo -> score alto."""
    if hi == lo:
        return 0.0
    x = (valor - lo) / (hi - lo)
    x = min(max(x, 0.0), 1.0)
    return (1 - x) * 100.0 if direcao == "baixa_adversa" else x * 100.0


def calcular(setor: str, componentes: dict[str, dict]) -> dict:
    """Calcula o índice do setor.

    componentes: {nome: {"valor": v, "score": 0-100 ou None, "motivo": str}}.
    Devolve dict com score, nivel, cobertura, componentes_usados e motivos.
    """
    if setor not in ESPECIFICACAO:
        return {"score": None, "nivel": "DESCONHECIDO", "motivos": [f"setor desconhecido: {setor}"],
                "cobertura": 0.0, "componentes_usados": [], "componentes_ausentes": [], "versao": VERSAO}
    espec = ESPECIFICACAO[setor]
    peso_total = sum(c.peso for c in espec)
    usados, ausentes, motivos = [], [], []
    soma = 0.0
    peso_usado = 0.0
    essenciais_ok = True
    for c in espec:
        info = componentes.get(c.nome, {})
        score = info.get("score")
        if score is None:
            ausentes.append(c.nome)
            motivos.append(f"{c.nome}: ausente ({info.get('motivo', 'sem dado')})")
            if c.essencial:
                essenciais_ok = False
            continue
        score = float(min(max(score, 0.0), 100.0))
        soma += score * c.peso
        peso_usado += c.peso
        usados.append({"nome": c.nome, "peso": c.peso, "score": round(score, 1),
                       "valor": info.get("valor"), "motivo": info.get("motivo", "")})
    cobertura = peso_usado / peso_total if peso_total else 0.0
    if not essenciais_ok or cobertura < COBERTURA_MINIMA:
        motivos.append(f"dados insuficientes (cobertura {cobertura*100:.0f}% < {COBERTURA_MINIMA*100:.0f}% ou essencial ausente)")
        return {"score": None, "nivel": "DADOS_INSUFICIENTES", "motivos": motivos,
                "cobertura": round(cobertura, 3), "componentes_usados": usados,
                "componentes_ausentes": ausentes, "versao": VERSAO}
    # renormaliza pelo peso efetivamente usado
    score_final = soma / peso_usado if peso_usado else 0.0
    return {"score": round(score_final, 1), "nivel": nivel(score_final), "motivos": motivos,
            "cobertura": round(cobertura, 3), "componentes_usados": usados,
            "componentes_ausentes": ausentes, "versao": VERSAO}
