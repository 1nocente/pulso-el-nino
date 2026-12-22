"""Cidades-sentinela do MVP: 15 capitais, 3 por região geográfica do Brasil.

As coordenadas foram conferidas contra o retorno da API do Open-Meteo (que
ajusta o ponto ao pixel do modelo e informa o centroide usado). O fuso local
define o "dia climático" de cada cidade.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class Cidade:
    codigo: str
    nome: str
    uf: str
    regiao: str
    latitude: float
    longitude: float
    fuso: str = "America/Sao_Paulo"

    def as_dict(self) -> dict:
        return asdict(self)


CIDADES_SENTINELA: tuple[Cidade, ...] = (
    # Norte
    Cidade("MAN", "Manaus", "AM", "Norte", -3.1019, -60.0250, "America/Manaus"),
    Cidade("BEL", "Belém", "PA", "Norte", -1.4558, -48.4902, "America/Belem"),
    Cidade("PVH", "Porto Velho", "RO", "Norte", -8.7608, -63.8999, "America/Porto_Velho"),
    # Nordeste
    Cidade("SSA", "Salvador", "BA", "Nordeste", -12.9711, -38.5108, "America/Bahia"),
    Cidade("FOR", "Fortaleza", "CE", "Nordeste", -3.7172, -38.5433, "America/Fortaleza"),
    Cidade("REC", "Recife", "PE", "Nordeste", -8.0476, -34.8770, "America/Recife"),
    # Centro-Oeste
    Cidade("CGB", "Cuiabá", "MT", "Centro-Oeste", -15.6014, -56.0979, "America/Cuiaba"),
    Cidade("BSB", "Brasília", "DF", "Centro-Oeste", -15.7939, -47.8828, "America/Sao_Paulo"),
    Cidade("CGR", "Campo Grande", "MS", "Centro-Oeste", -20.4697, -54.6201, "America/Campo_Grande"),
    # Sudeste
    Cidade("SPO", "São Paulo", "SP", "Sudeste", -23.5505, -46.6333, "America/Sao_Paulo"),
    Cidade("RIO", "Rio de Janeiro", "RJ", "Sudeste", -22.9068, -43.1729, "America/Sao_Paulo"),
    Cidade("BHZ", "Belo Horizonte", "MG", "Sudeste", -19.9167, -43.9345, "America/Sao_Paulo"),
    # Sul
    Cidade("POA", "Porto Alegre", "RS", "Sul", -30.0346, -51.2177, "America/Sao_Paulo"),
    Cidade("FLN", "Florianópolis", "SC", "Sul", -27.5954, -48.5480, "America/Sao_Paulo"),
    Cidade("CWB", "Curitiba", "PR", "Sul", -25.4284, -49.2733, "America/Sao_Paulo"),
)

POR_CODIGO = {c.codigo: c for c in CIDADES_SENTINELA}


def tabela_cidades() -> list[dict]:
    return [c.as_dict() for c in CIDADES_SENTINELA]
