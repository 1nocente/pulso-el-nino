#!/usr/bin/env python
"""CLI de coleta por fonte. Uso: python scripts/coletar.py <fonte> [opções]

Fontes: noaa | open_meteo | ons | inpe | todas
Cada execução grava snapshot bruto (quando aplicável), atualiza a tabela tratada
(Parquet, idempotente) e registra a execução em `execucoes_pipeline`.
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import pandas as pd  # noqa: E402

from pulso import armazenamento as arm  # noqa: E402
from pulso import cidades as cid  # noqa: E402
from pulso import qualidade as q  # noqa: E402
from pulso.fontes import chirps, inmet, inpe, noaa, ons, open_meteo  # noqa: E402
from pulso.fontes.http import ErroFonte, obter  # noqa: E402


def coletar_noaa() -> dict:
    inicio = arm.agora_utc()
    conteudos, rel = {}, {"lidos": 0, "aceitos": 0, "rejeitados": 0}
    for chave, url in noaa.URLS.items():
        r = obter(url)
        arm.salvar_snapshot("noaa", url.rsplit("/", 1)[-1], r.conteudo, url, inicio)
        conteudos[chave] = r.conteudo
    df = noaa.buscar_e_parsear(conteudos)
    aceitos, r1 = q.validar_enso(df)
    aceitos["coletado_em_utc"] = inicio
    aceitos["versao_metodologia"] = "noaa-cpc"
    arm.salvar_tratado("enso_indices", aceitos, chave=["indice", "referencia"], fonte="noaa_cpc")
    rel = {"lidos": r1["lidos"], "aceitos": r1["aceitos"], "rejeitados": r1["rejeitados"]}
    return {"fonte": "noaa_roni", "workflow": "coleta-pacifico", "inicio": inicio,
            "status": "SUCESSO", "rel": rel}


def coletar_open_meteo(usar_historico: bool = True, dias_forecast: int = 7) -> list[dict]:
    """Coleta previsão para as 15 cidades e (opcional) arquivo ERA5 recente.

    Economia de API: uma chamada por cidade para previsão; uma por cidade para
    arquivo (últimos 40 dias). 15 cidades = 30 chamadas, muito abaixo do limite.
    """
    inicio = arm.agora_utc()
    previsoes, historicos = [], []
    erros = 0
    for c in cid.CIDADES_SENTINELA:
        try:
            url = open_meteo.montar_url_forecast(c.latitude, c.longitude, c.fuso, dias_forecast)
            r = obter(url)
            previsoes.append(open_meteo.parsear_forecast(r.conteudo, c.codigo, inicio))
        except (ErroFonte, ValueError):
            erros += 1
    if previsoes:
        prev = pd.concat(previsoes, ignore_index=True)
        arm.salvar_tratado("previsao_cidade_dia", prev,
                           chave=["cidade", "emitido_em", "valido_para"], fonte="open_meteo")
    if usar_historico:
        fim = pd.Timestamp.now(tz="UTC").tz_convert("America/Sao_Paulo").date() - pd.Timedelta(days=5)
        ini = fim - pd.Timedelta(days=40)
        for c in cid.CIDADES_SENTINELA:
            try:
                url = open_meteo.montar_url_archive(c.latitude, c.longitude, c.fuso,
                                                    str(ini), str(fim))
                r = obter(url, timeout=90)
                historicos.append(open_meteo.parsear_archive(r.conteudo, c.codigo, inicio))
            except (ErroFonte, ValueError):
                erros += 1
        if historicos:
            hist = pd.concat(historicos, ignore_index=True)
            aceitos, rel = q.validar_clima(hist)
            arm.salvar_tratado("clima_cidade_dia", aceitos,
                               chave=["cidade", "data_local"], fonte="open_meteo")
    status = "SUCESSO" if erros == 0 else ("PARCIAL" if (previsoes or historicos) else "FALHA")
    return [{"fonte": "open_meteo", "workflow": "coleta-brasil", "inicio": inicio,
             "status": status, "rel": {"lidos": len(previsoes) + len(historicos),
                                       "aceitos": len(previsoes) + len(historicos) - erros,
                                       "rejeitados": erros},
             "erro_codigo": None if erros == 0 else "ERRO_PARCIAL",
             "erro_resumo": None if erros == 0 else f"{erros} chamadas falharam"}]


def coletar_ons() -> list[dict]:
    """Baixa EAR e ENA do ano corrente (e anterior se o catálogo indicar) e valida."""
    inicio = arm.agora_utc()
    ano_atual = pd.Timestamp.now(tz="UTC").year
    resultados = []
    for tipo, parser, tabela in (("ear", ons.parsear_ear, "energia_ear_dia"),
                                 ("ena", ons.parsear_ena, "energia_ena_dia")):
        try:
            cat = obter(ons.url_catalogo(tipo))
            arm.salvar_snapshot("ons", f"catalogo_{tipo}.json", cat.conteudo, ons.url_catalogo(tipo), inicio)
            anos = ons.anos_disponiveis(cat.conteudo, tipo) or [ano_atual]
            ano = max([a for a in anos if a <= ano_atual] or [ano_atual])
            url = ons.url_csv(tipo, ano)
            r = obter(url, timeout=90)
            arm.salvar_snapshot("ons", f"{tipo.upper()}_DIARIO_SUBSISTEMA_{ano}.csv", r.conteudo, url, inicio)
            df = parser(r.conteudo, inicio)
            aceitos, rel = q.validar_clima(df)
            arm.salvar_tratado(tabela, aceitos, chave=["data", "subsistema"], fonte="ons")
            resultados.append({"fonte": f"ons_{tipo}", "workflow": "coleta-brasil",
                               "inicio": inicio, "status": "SUCESSO",
                               "rel": {"lidos": rel["lidos"], "aceitos": rel["aceitos"],
                                       "rejeitados": rel["rejeitados"]}})
        except Exception as e:  # noqa: BLE001
            resultados.append({"fonte": f"ons_{tipo}", "workflow": "coleta-brasil",
                               "inicio": inicio, "status": "FALHA",
                               "rel": {"lidos": 0, "aceitos": 0, "rejeitados": 0},
                               "erro_codigo": type(e).__name__, "erro_resumo": str(e)[:200]})
    return resultados


def coletar_inpe(dias: int = 2, incluir_hoje: bool = False) -> dict:
    """Coleta os últimos `dias` arquivos diários de focos do INPE (Brasil).

    O arquivo do dia corrente está em andamento (parcial). Por padrão só se
    coletam dias COMPLETOS (ontem para trás). Se `incluir_hoje=True`, o dia de
    hoje é coletado marcado com `parcial=True` e fica fora de rankings e
    comparações (o consumidor deve filtrar `parcial == False`).
    """
    inicio = arm.agora_utc()
    hoje = pd.Timestamp.now(tz="UTC").normalize()
    partes = []
    erros = 0
    k_inicio = 0 if incluir_hoje else 1
    for k in range(k_inicio, dias + k_inicio):
        dia_ts = hoje - pd.Timedelta(days=k)
        dia = dia_ts.strftime("%Y-%m-%d")
        parcial = bool(k == 0)
        try:
            url = inpe.url_dia(dia)
            r = obter(url, timeout=90)
            arm.salvar_snapshot("inpe", f"focos_diario_br_{dia.replace('-', '')}.csv",
                                r.conteudo, url, inicio)
            partes.append(inpe.parsear_focos(r.conteudo, dia, parcial=parcial))
        except (ErroFonte, ValueError):
            erros += 1
    if not partes:
        return {"fonte": "inpe_queimadas", "workflow": "coleta-brasil", "inicio": inicio,
                "status": "FALHA", "rel": {"lidos": 0, "aceitos": 0, "rejeitados": dias},
                "erro_codigo": "SEM_ARQUIVO", "erro_resumo": "nenhum CSV diário disponível"}
    df = pd.concat(partes, ignore_index=True)
    arm.salvar_tratado("fogo_dia", df, chave=["data", "estado", "bioma"], fonte="inpe_queimadas")
    status = "SUCESSO" if erros == 0 else "PARCIAL"
    return {"fonte": "inpe_queimadas", "workflow": "coleta-brasil", "inicio": inicio,
            "status": status, "rel": {"lidos": len(df), "aceitos": len(df), "rejeitados": erros}}


def coletar_chirps(anos: int = 30, intervalo_s: float = 0.6, max_meses: int | None = None,
                   meses_alvo: list[tuple[int, int]] | None = None) -> dict:
    """Coleta CHIRPS v3.0 mensal (recorte América Latina) e agrega por cidade.

    - Lê o índice do diretório para descobrir os meses disponíveis.
    - Baixa no máximo `anos*12` rasters, um por vez, extrai a chuva das 15 cidades,
      descarta o raster (nunca é guardado no repo) e grava só o agregado.
    - Pausa entre downloads (educado; o servidor aplica 429).
    - Se um mês falhar, segue (dado parcial é aceito e declarado).
    """
    import time
    inicio = arm.agora_utc()
    try:
        idx = obter(chirps.BASE + "/", timeout=60)
    except ErroFonte as e:
        return {"fonte": "chirps_v3", "workflow": "coleta-chuva-longa", "inicio": inicio,
                "status": "FALHA", "rel": {"lidos": 0, "aceitos": 0, "rejeitados": 0},
                "erro_codigo": "INDICE_FALHOU", "erro_resumo": str(e)[:200]}
    meses = chirps.meses_disponiveis(idx.conteudo)
    if not meses:
        return {"fonte": "chirps_v3", "workflow": "coleta-chuva-longa", "inicio": inicio,
                "status": "FALHA", "rel": {"lidos": 0, "aceitos": 0, "rejeitados": 0},
                "erro_codigo": "INDICE_VAZIO", "erro_resumo": "nenhum mês no índice"}
    # últimos `anos` anos (limita volume)
    ano_max = max(a for a, _ in meses)
    meses = [(a, m) for a, m in meses if a >= ano_max - anos + 1]
    existentes = arm.ler_tratado("chuva_mensal_chirps")
    ja = set()
    if not existentes.empty:
        ja = set(zip(existentes["referencia"].str[:4].astype(int),
                     existentes["referencia"].str[5:7].astype(int)))
    if meses_alvo:
        meses = [m for m in meses if m in set(meses_alvo)]
    else:
        # prioriza o período recente (do mais novo para o mais antigo) — cobre
        # 1991–2020 (climatologia) e os últimos anos rapidamente
        meses = sorted(meses, reverse=True)
    pendentes = [m for m in meses if m not in ja]
    if max_meses:
        pendentes = pendentes[:max_meses]
    partes, erros, baixados = [], 0, 0
    for ano, mes in pendentes:
        try:
            r = obter(chirps.url_mes(ano, mes), timeout=120, tentativas=2, pausa=3.0)
            partes.append(chirps.extrair_cidades(r.conteudo, cid.CIDADES_SENTINELA,
                                                 f"{ano:04d}-{mes:02d}"))
            baixados += 1
            time.sleep(intervalo_s)
        except Exception:  # noqa: BLE001
            erros += 1
    if not partes:
        return {"fonte": "chirps_v3", "workflow": "coleta-chuva-longa", "inicio": inicio,
                "status": "SUCESSO" if not erros else "PARCIAL",
                "rel": {"lidos": len(ja), "aceitos": len(ja), "rejeitados": erros},
                "erro_resumo": None if not erros else f"{erros} meses falharam (429/timeout)"}
    df = chirps.parsear_agregado(pd.concat(partes, ignore_index=True))
    df["coletado_em_utc"] = inicio
    arm.salvar_tratado("chuva_mensal_chirps", df, chave=["cidade", "referencia"], fonte="chirps_v3")
    status = "SUCESSO" if erros == 0 else "PARCIAL"
    return {"fonte": "chirps_v3", "workflow": "coleta-chuva-longa", "inicio": inicio,
            "status": status, "rel": {"lidos": len(df) + erros, "aceitos": len(df), "rejeitados": erros}}


def coletar_open_meteo_current() -> dict:
    """Coleta o tempo PRESENTE (bloco `current` da Forecast API) das 15 cidades.

    É modelo numérico, não estação e não reanálise. Uma chamada por cidade.
    Grava `clima_agora_cidade` (snapshot da última leitura por cidade) com o
    timestamp de emissão da fonte e o de coleta pelo sistema.
    """
    inicio = arm.agora_utc()
    linhas, erros = [], 0
    for c in cid.CIDADES_SENTINELA:
        try:
            url = open_meteo.montar_url_current(c.latitude, c.longitude, c.fuso)
            r = obter(url, timeout=30)
            reg = open_meteo.parsear_current(r.conteudo, c.codigo, inicio)
            reg["nome"] = c.nome
            reg["uf"] = c.uf
            reg["regiao"] = c.regiao
            linhas.append(reg)
        except (ErroFonte, ValueError):
            erros += 1
    if linhas:
        df = pd.DataFrame(linhas)
        arm.salvar_tratado("clima_agora_cidade", df, chave=["cidade"], fonte="open_meteo_current")
    status = "SUCESSO" if erros == 0 else ("PARCIAL" if linhas else "FALHA")
    return {"fonte": "open_meteo_current", "workflow": "coleta-brasil", "inicio": inicio,
            "status": status, "rel": {"lidos": len(linhas) + erros, "aceitos": len(linhas),
                                      "rejeitados": erros},
            "erro_codigo": None if erros == 0 else "ERRO_PARCIAL",
            "erro_resumo": None if erros == 0 else f"{erros} chamadas falharam"}


def coletar_inmet_avisos() -> dict:
    """Coleta o feed RSS oficial de avisos do INMET (vigentes e recentes).

    Grava o snapshot do XML em data/bruto/inmet/ e a tabela tratada
    `inmet_avisos` (texto original da fonte, sem edição). `vigente` é derivado
    do intervalo inicio/fim do aviso; a UI recalcula com o relógio dela.
    """
    inicio = arm.agora_utc()
    try:
        r = obter(inmet.URL_RSS, timeout=45)
        arm.salvar_snapshot("inmet", "avisos_rss.xml", r.conteudo, inmet.URL_RSS, inicio)
        avisos = inmet.parsear_rss(r.conteudo, inicio)
    except (ErroFonte, ValueError) as e:
        return {"fonte": "inmet_avisos", "workflow": "coleta-brasil", "inicio": inicio,
                "status": "FALHA", "rel": {"lidos": 0, "aceitos": 0, "rejeitados": 1},
                "erro_codigo": "RSS_FALHOU", "erro_resumo": str(e)[:200]}
    if not avisos:
        # feed válido e sem avisos: registra tabela vazia com as colunas
        df = pd.DataFrame(columns=["id", "titulo", "evento", "severidade", "status_fonte",
                                   "inicio_utc", "fim_utc", "descricao", "areas", "link",
                                   "link_grafico", "pub_date", "coletado_em_utc"])
    else:
        df = pd.DataFrame(avisos)
    arm.salvar_tratado("inmet_avisos", df, chave=["id"], fonte="inmet_avisos")
    return {"fonte": "inmet_avisos", "workflow": "coleta-brasil", "inicio": inicio,
            "status": "SUCESSO", "rel": {"lidos": len(df), "aceitos": len(df), "rejeitados": 0}}


def registrar_execucoes(lista: list[dict]) -> None:
    linhas = []
    for e in lista:
        fim = arm.agora_utc()
        # sufixo único por execução (mesmo segundo não colide)
        sufixo = f"{fim[11:19].replace(':', '')}-{len(linhas)}"
        linhas.append(q.registro_execucao(
            e["fonte"], e["workflow"], e["inicio"], fim, e["status"], e["rel"],
            e.get("erro_codigo"), e.get("erro_resumo"), sufixo=sufixo))
    if linhas:
        df = pd.DataFrame(linhas)
        # mesmo timestamp/fonte repetido não duplica o registro de execução
        df = df.drop_duplicates(subset=["fonte", "inicio_utc"], keep="last")
        arm.salvar_tratado("execucoes_pipeline", df, chave=["id"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Coleta Pulso El Niño")
    ap.add_argument("fonte", choices=["noaa", "open_meteo", "ons", "inpe", "chirps", "inmet",
                                       "todas"])
    ap.add_argument("--sem-historico", action="store_true",
                    help="não baixar reanálise ERA5 do Open-Meteo (só previsão)")
    ap.add_argument("--dias-inpe", type=int, default=2)
    ap.add_argument("--incluir-hoje-inpe", action="store_true",
                    help="coleta também o dia corrente (marcado parcial, fora de rankings)")
    ap.add_argument("--anos-chirps", type=int, default=30)
    ap.add_argument("--max-meses-chirps", type=int, default=None)
    ap.add_argument("--meses-chirps", type=str, default=None)
    args = ap.parse_args(argv)
    execucoes: list[dict] = []
    alvos = (["noaa", "open_meteo", "ons", "inpe", "inmet"] if args.fonte == "todas"
             else [args.fonte])
    for alvo in alvos:
        try:
            if alvo == "noaa":
                execucoes.append(coletar_noaa())
            elif alvo == "open_meteo":
                execucoes.extend(coletar_open_meteo(usar_historico=not args.sem_historico))
                execucoes.append(coletar_open_meteo_current())
            elif alvo == "ons":
                execucoes.extend(coletar_ons())
            elif alvo == "inpe":
                execucoes.append(coletar_inpe(dias=args.dias_inpe,
                                              incluir_hoje=args.incluir_hoje_inpe))
            elif alvo == "inmet":
                execucoes.append(coletar_inmet_avisos())
            elif alvo == "chirps":
                alvo_meses = None
                if args.meses_chirps:
                    alvo_meses = []
                    for par in args.meses_chirps.split(","):
                        a, m = par.strip().split("-")
                        alvo_meses.append((int(a), int(m)))
                execucoes.append(coletar_chirps(anos=args.anos_chirps,
                                                max_meses=args.max_meses_chirps,
                                                meses_alvo=alvo_meses))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            execucoes.append({"fonte": alvo, "workflow": "coleta", "inicio": arm.agora_utc(),
                              "status": "FALHA", "rel": {"lidos": 0, "aceitos": 0, "rejeitados": 0},
                              "erro_codigo": type(e).__name__, "erro_resumo": str(e)[:200]})
    registrar_execucoes(execucoes)
    for e in execucoes:
        print(f"[{e['status']}] {e['fonte']}: {e['rel']}")
    return 0 if all(e["status"] in ("SUCESSO", "PARCIAL") for e in execucoes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
