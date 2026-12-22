"""Incidentes técnicos (infraestrutura de dados) e ambientais (episódios observados).

Separados por construção:
- Técnico: falha de coleta, atraso, dado malformado, rejeição, armazenamento.
- Ambiental: episódio meteorológico/energético observado (ex.: chuva extrema),
  detectado com histerese e deduplicação. É episódio observado, NÃO desastre
  confirmado.

Severidades: INFO, BAIXA, MEDIA, ALTA, CRITICA (definições em docs/operacao.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field

SEVERIDADES = ("INFO", "BAIXA", "MEDIA", "ALTA", "CRITICA")


@dataclass
class Incidente:
    id: str
    categoria: str  # "tecnico" | "ambiental"
    tipo: str
    escopo: str
    severidade: str
    detectado_em: str
    encerrado_em: str | None = None
    descricao: str = ""
    evidencias: dict = field(default_factory=dict)
    status: str = "ABERTO"
    notas: str = ""

    def duracao_h(self) -> float | None:
        if not self.encerrado_em:
            return None
        from datetime import datetime
        a = datetime.fromisoformat(self.detectado_em.replace("Z", "+00:00"))
        b = datetime.fromisoformat(self.encerrado_em.replace("Z", "+00:00"))
        return (b - a).total_seconds() / 3600.0


def severidade_atraso(fonte: str, atraso_dias: float, cadencia_dias: int) -> str:
    """Severidade de um atraso relativo à cadência esperada da fonte.

    Fonte mensal (cadência 31d) atrasada 1 dia -> INFO, nunca CRITICA.
    """
    razao = atraso_dias / max(cadencia_dias, 1)
    if razao <= 0.1:
        return "INFO"
    if razao <= 0.3:
        return "BAIXA"
    if razao <= 0.6:
        return "MEDIA"
    if razao <= 1.0:
        return "ALTA"
    return "CRITICA"


def severidade_falha_coleta(fonte: str, tentativas_falhas: int) -> str:
    if tentativas_falhas <= 0:
        return "INFO"
    if tentativas_falhas == 1:
        return "MEDIA"
    if tentativas_falhas <= 3:
        return "ALTA"
    return "CRITICA"


# --- Incidentes ambientais com histerese e deduplicação -------------------
@dataclass
class DetectorEpisodio:
    """Detector genérico com histerese e direção configurável.

    `menor_que=False` (padrão, métricas onde valores ALTOS indicam evento — ex.:
    chuva extrema em percentil): abre com `score >= entra`, fecha com `score < sai`.

    `menor_que=True` (métricas onde valores BAIXOS indicam evento — ex.: SPI,
    anomalia de chuva, EAR): abre com `score <= entra` (limiar de entrada deve ser
    o limiar de déficit, p.ex. -1.0) e fecha com `score > sai` (p.ex. -0.5).
    Antes, o detector comparava sempre com `>=`, então um SPI positivo abria
    "seca" espúria — com `menor_que=True` isso não acontece.
    """
    escopo: str
    tipo: str
    entra: float
    sai: float
    menor_que: bool = False
    ativo: bool = False
    aberto_em: str | None = None
    pico: float = 0.0
    contador: int = 0

    def _extremo(self, score: float) -> float:
        """Valor que representa o pior momento do episódio (pico na direção do evento)."""
        return min(self.pico, score) if self.menor_que else max(self.pico, score)

    def _abre(self, score: float) -> bool:
        return score <= self.entra if self.menor_que else score >= self.entra

    def _fecha(self, score: float) -> bool:
        return score > self.sai if self.menor_que else score < self.sai

    def atualizar(self, score: float | None, quando: str) -> dict | None:
        """Recebe um score no instante `quando`. Devolve evento se houve transição."""
        if score is None:
            return None
        if not self.ativo and self._abre(score):
            self.ativo = True
            self.aberto_em = quando
            self.pico = score
            self.contador += 1
            return {"evento": "abertura", "escopo": self.escopo, "tipo": self.tipo,
                    "quando": quando, "score": score,
                    "id": f"{self.tipo}:{self.escopo}:{self.aberto_em}"}
        if self.ativo:
            self.pico = self._extremo(score)
            if self._fecha(score):
                evento = {"evento": "fechamento", "escopo": self.escopo, "tipo": self.tipo,
                          "quando": quando, "score": score, "pico": self.pico,
                          "id": f"{self.tipo}:{self.escopo}:{self.aberto_em}"}
                self.ativo = False
                self.aberto_em = None
                self.pico = 0.0
                return evento
        return None
