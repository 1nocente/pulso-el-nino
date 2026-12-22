"""Boletim semanal determinístico por template (sem LLM, sem chave).

O template é o caminho principal e sempre funciona offline. Um resumo por LLM
seria opcional e nunca substitui o determinístico. Toda frase deriva de dados
reais e cita fonte e data.
"""

from __future__ import annotations


def _fmt(v, casas=2, sufixo=""):
    if v is None:
        return "n/d"
    try:
        return f"{v:+.{casas}f}{sufixo}" if v >= 0 else f"{v:.{casas}f}{sufixo}"
    except TypeError:
        return str(v)


def gerar_boletim(contexto: dict) -> str:
    """contexto: dict com fase ENSO, valores, saúde das fontes, data de referência."""
    linhas = []
    linhas.append("# Boletim semanal — Pulso El Niño")
    linhas.append("")
    linhas.append("> Projeto experimental de portfólio. Não é alerta oficial e não substitui os órgãos competentes.")
    linhas.append("")
    ref = contexto.get("referencia_boletim", "—")
    linhas.append(f"Referência do boletim: **{ref}** (UTC).")
    linhas.append("")
    linhas.append("## 1. Estado do ENSO (Pacífico)")
    enso = contexto.get("enso", {})
    if enso:
        linhas.append(
            f"- RONI vigente: **{_fmt(enso.get('roni'))} °C** "
            f"(referência {enso.get('roni_ref', 'n/d')}) — fase classificada: **{enso.get('fase', 'n/d')}**."
        )
        if enso.get("episodio_vigente"):
            linhas.append(
                f"- **Episódio confirmado** pela regra de 5 sobreposições consecutivas: "
                f"{enso['episodio_vigente']}."
            )
        else:
            linhas.append(
                "- **Não há episódio confirmado** pela regra de 5 sobreposições consecutivas; "
                "a fase acima é limiar atingido no último trimestre móvel (RONI), "
                "não um episódio confirmado."
            )
        if enso.get("oni") is not None:
            linhas.append(f"- ONI (comparação histórica): {_fmt(enso.get('oni'))} °C (referência {enso.get('oni_ref', 'n/d')}).")
        if enso.get("semanal_nino34") is not None:
            linhas.append(f"- Anomalia semanal Niño 3.4: {_fmt(enso.get('semanal_nino34'))} °C "
                          f"(semana de {enso.get('semanal_ref', 'n/d')}).")
        linhas.append("- Fonte: NOAA/CPC (RONI, ONI, semanal). Índice mensal não é métrica ao vivo.")
    else:
        linhas.append("- Sem dados ENSO disponíveis no momento.")
    linhas.append("")
    linhas.append("## 2. Brasil (cidades-sentinela)")
    brasil = contexto.get("brasil", [])
    if brasil:
        for item in brasil:
            linhas.append(
                f"- {item['cidade']}: chuva 30d {item.get('chuva_30d', 'n/d')} mm "
                f"(anomalia {item.get('anomalia_chuva', 'n/d')} mm), "
                f"temp. máxima {item.get('temp_max', 'n/d')} °C "
                f"(anomalia {item.get('anomalia_temp', 'n/d')} °C)."
            )
        linhas.append("- Fonte: Open-Meteo (reanálise ERA5 para histórico; modelo para previsão). Não é estação oficial.")
    else:
        linhas.append("- Sem dados climáticos disponíveis no momento.")
    linhas.append("")
    linhas.append("## 3. Energia (ONS — EAR/ENA por subsistema)")
    energia = contexto.get("energia", [])
    if energia:
        for item in energia:
            linhas.append(
                f"- {item['subsistema']}: EAR {item.get('ear_pct', 'n/d')}% "
                f"({item.get('ear_mwmes', 'n/d')} MWmês), ENA {item.get('ena_pct_mlt', 'n/d')}% da MLT."
            )
        linhas.append("- Fonte: ONS Dados Abertos (CC-BY). EAR/ENA não medem apagão.")
    else:
        linhas.append("- Sem dados de energia disponíveis no momento.")
    linhas.append("")
    linhas.append("## 4. Saúde das coletas (NOC)")
    saude = contexto.get("saude", [])
    if saude:
        for item in saude:
            linhas.append(
                f"- {item['fonte']}: {item['estado']} — referência {item.get('referencia', 'n/d')}, "
                f"fim do período {item.get('fim_periodo', 'n/d')}, publicação esperada "
                f"{item.get('publicacao_esperada', 'n/d')}, última coleta {item.get('ultima_coleta_utc', 'n/d')} "
                f"(atraso {item.get('atraso_dias', 'n/d')} d)."
            )
    else:
        linhas.append("- Sem registro de saúde das fontes.")
    linhas.append("")
    linhas.append("## 5. Incidentes")
    inc = contexto.get("incidentes", [])
    if inc:
        for item in inc:
            linhas.append(f"- [{item.get('categoria')}/{item.get('severidade')}] {item.get('tipo')} — {item.get('escopo')} ({item.get('status')}).")
    else:
        linhas.append("- Nenhum incidente aberto no período.")
    linhas.append("")
    linhas.append("_Boletim gerado por template determinístico a partir das tabelas tratadas. "
                  "Associação não é causalidade._")
    return "\n".join(linhas)
