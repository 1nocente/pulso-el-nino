# Pulso El Niño

🌐 **Dashboard ao vivo:** https://pulso-el-nino.streamlit.app/
📂 **Repositório GitHub:** https://github.com/1nocente/pulso-el-nino

**Plataforma brasileira de inteligência climática e monitoramento NOC.**

> ⚠️ **Projeto experimental de portfólio. Não é alerta oficial e não substitui os
> órgãos competentes** (NOAA/CPC, CPTEC/INPE, INMET, CEMADEN, Defesa Civil, ONS).

Observatório público que acompanha a evolução do ENSO (El Niño, La Niña e
neutralidade) e seus sinais no Brasil — chuva, seca, calor, fogo e energia — com
a disciplina de um centro de operações: **cada número tem fonte, data, método e
estado de saúde da coleta**.

**Pergunta central:** quando o El Niño (ou a La Niña) aperta, o que acontece com o
clima e a energia do Brasil — e dá para antecipar o risco com evidências?

## O que está funcionando (capacidades reais)

- **Monitor ENSO (Pacífico):** RONI, ONI e anomalias semanais Niño 1+2/3/3.4/4 da
  NOAA/CPC, com série histórica (1950–presente) e detecção de episódios pela regra
  oficial (5 sobreposições ≥ ±0,5 °C).
- **Monitor Brasil:** 15 cidades-sentinela (3 capitais por região), chuva e
  temperatura (reanálise ERA5 + previsão Open-Meteo), anomalias, percentis, mapa.
- **Energia:** EAR e ENA diárias por subsistema do SIN (ONS Dados Abertos).
- **Fogo:** focos de calor diários do INPE (pixel de satélite; **não** é incêndio confirmado).
- **Observabilidade NOC:** saúde das fontes por cadência esperada
  (`SAUDAVEL/ATRASADO/DEGRADADO/INDISPONIVEL/DESCONHECIDO`), registro de execuções,
  incidentes técnicos separados de episódios ambientais.
- **Índice experimental explicável** por setor (0–100, versionado, com motivos e
  cobertura; "dados insuficientes" quando faltam componentes — nunca verde).
- **SPI-3/6/12 (índice experimental de seca)** com CHIRPS v3.0 (30 anos, 15 cidades),
  Gamma ajustada por mês final do acumulado (amostra mínima de 20 anos por mês),
  + climatologia 1991–2020. **Ainda não validado contra o produto do CHC** → tratado
  como experimental, não oficial.
- **Laboratório ML:** backtest cronológico ElasticNet vs. baseline **climatologia expansiva
  do treino** (média do alvo calculada só até a data de corte de cada fold), usando o RONI
  **já publicado** na data de origem (defasagem real de publicação) e features padronizadas
  só no treino — ganho marginal de **0,5%** em MAE (8/15 cidades), R² ≈ 0 → **experimento,
  não promovido**.
- **Correlação ENSO × chuva com defasagem** (0–6 meses) em 30 anos, por cidade,
  somente em meses consecutivos (lacuna não vira defasagem errada).
- **Saúde NOC com 4 datas** (referência, fim do período, publicação esperada, última coleta)
  e CHIRPS incluído: RONI de SON/2026 em 22/12/2026 é **SAUDAVEL** (atraso 37 d, tolerância 45 d).
- **Boletim semanal determinístico** (template, sem LLM, sem chave).
- **Dashboard Streamlit** em pt-BR, 10 páginas, lê dados reais tratados.
- **Página "Brasil agora"**: tempo presente do Open-Meteo (bloco `current`, modelo — não
  reanálise) em marcadores pontuais das 15 cidades-sentinela, **sem interpolação**, e os
  **avisos oficiais vigentes do INMET** (feed RSS, texto e severidade originais), com badge
  `AO VIVO` / `DESATUALIZADO` por tolerância (15 min clima, 5 min INMET) e, em cada card,
  emitido pela fonte / válido até / coletado pelo sistema. Seção separada de **registros
  públicos da Defesa Civil (IDAP)** — estado vazio explícito, não é interceptação de sinal.

Nada aqui é número inventado: toda tabela tratada deriva de coletas reais em
`data/bruto/` (com hash) e `data/tratado/`.

## Arquitetura

```text
Fontes oficiais → GitHub Actions (coleta) → snapshots brutos versionados
→ contratos + testes → tabelas tratadas (Parquet) + manifesto de execução
→ análise (anomalia, índice, correlação) → Streamlit + boletim
Falhas e frescor ─────────────────────────→ saúde das coletas (NOC)
```

## Stack (custo zero)

Python 3.12 · pandas · NumPy · SciPy · scikit-learn · PyArrow/Parquet ·
Streamlit · Plotly · GitHub Actions · Streamlit Community Cloud. Sem chave de API,
sem cartão, sem LLM obrigatório.

## Fontes (ver `docs/fontes.md`)

| Fonte | Uso | Tipo | Licença |
|---|---|---|---|
| NOAA/CPC | RONI, ONI, semanal Niño | índice oficial | domínio público |
| Open-Meteo | chuva/temperatura (15 cidades) | reanálise ERA5 + modelo | CC BY 4.0 |
| ONS Dados Abertos | EAR/ENA por subsistema | observação operacional | CC-BY |
| INPE Queimadas | focos de calor | satélite (pixel quente) | atribuição INPE |
| CHIRPS v3.0 (UCSB) | chuva mensal longa (SPI Experimental, correlação) | satélite + estações | CC BY 4.0 |
| INMET (avisos RSS) | avisos meteorológicos vigentes | aviso oficial | domínio público |
| Open-Meteo `current` | tempo presente (15 cidades) | modelo numérico | CC BY 4.0 |

Fontes ainda condicionais (INMET estações automáticas, IDAP, NASA GPM, ERA5-Land, CEMADEN, ANA) só entram após
viabilidade documentada — não bloqueiam o MVP.

## Metodologia (resumo; completo em `docs/metodologia.md`)

- **ENSO:** limiar ±0,5 °C por 5 sobreposições consecutivas (regra NOAA). Índice
  mensal não é "ao vivo".
- **Anomalia:** valor − climatologia do mês do ano (sazonalidade sempre considerada).
- **Z robusto:** (x − mediana) / (1,4826 × MAD); MAD zero → não calculado.
- **SPI-3/6/12 (experimental):** Gamma de 2 parâmetros ajustada por mês final do
  acumulado, amostra mínima de 20 anos por mês, correção de Thom para zeros; meses
  insuficientes ficam vazios. Ainda **não validado** contra o CHC — tratado como
  índice SPI Experimental, não oficial.
- **Índice experimental:** média ponderada de componentes normalizados 0–100,
  cobertura ≥ 80% e essenciais presentes; senão "dados insuficientes".
- **Correlação com defasagem:** Pearson com remoção da média mensal; exploração, não causalidade.

## O que fica no repositório

Só tabelas **processadas em Parquet** (`data/tratado/`) e snapshots brutos pequenos.
**Rasters brutos do CHIRPS nunca são versionados**: o pipeline baixa o TIF mensal,
agrega por cidade e descarta o raster — no repo fica apenas o agregado
(`chuva_mensal_chirps.parquet`, ~50 KB para 30 anos). Retenção e crescimento estimado
em `docs/operacao.md`.

## Instalação e reprodutibilidade

```bash
pip install -r requirements.txt -r requirements-coleta.txt -r requirements-dev.txt
python scripts/coletar.py todas      # coleta real → data/bruto + data/tratado
python scripts/reconstruir.py        # derivados + saúde + índice + boletim
python -m pytest -q                  # testes offline (fixtures reais e malformadas)
streamlit run app.py                 # dashboard local
```

Um comando reconstrói os tratados a partir dos snapshots e roda os testes:
`python scripts/reconstruir.py && python -m pytest -q`.

## Limitações (honestas)

- **Não é alerta oficial.** Correlação não demonstra causalidade.
- **EAR/ENA não medem apagão.** Foco de calor não é incêndio confirmado nem área queimada.
- **Cidades-sentinela não representam a região inteira.** Open-Meteo é reanálise/modelo,
  não estação oficial.
- **Chuva diária/reanálise (~40 dias)** no MVP: as "anomalias" diárias são vs. a média
  da própria janela curta — **NÃO** são climatologia histórica; por isso o índice por
  cidade fica `DADOS_INSUFICIENTES` nesses setores. **Chuva mensal longa vem do CHIRPS v3.0
  (1997–2026)** para SPI Experimental, climatologia 1991–2020 e correlação. O raster CHIRPS
  nunca é guardado: só o agregado por cidade.
- **Fogo (INPE):** só dias completos entram em rankings; o dia corrente é marcado
  `parcial=True` e excluído de comparações.
- **Retenção:** política em docs/operacao.md (INPE 30 d, previsões 5 emissões,
  execuções 180 d, manifesto 1 linha por arquivo) — ver estimativa de crescimento/ano.
- **Nenhum modelo preditivo foi promovido.** Baseline primeiro; resultado negativo é publicado.
- **Cron não é SLA** (GitHub Actions pode atrasar/desativar por inatividade);
  **Streamlit Community Cloud hiberna** e não é 24/7.
- Valores recentes da NOAA são revisáveis; revisões preservadas no bruto (hash + manifesto).

## Estrutura do repositório

```text
pulso-el-nino/
├── app.py                      # dashboard Streamlit
├── src/pulso/
│   ├── fontes/                 # noaa, open_meteo, ons, inpe, http
│   ├── analise.py              # anomalia, percentis, SPI, correlação, episódios
│   ├── indice.py               # índice experimental e motivos
│   ├── qualidade.py            # contratos e saúde das coletas
│   ├── incidentes.py           # episódios técnicos e ambientais (histerese)
│   ├── resumo.py               # boletim por template
│   ├── armazenamento.py        # snapshot + manifesto + Parquet idempotente
│   └── cidades.py              # 15 cidades-sentinela
├── scripts/coletar.py          # CLI por fonte
├── scripts/reconstruir.py      # tratados → derivados + saúde + índice + boletim
├── data/{bruto,tratado,exemplo}
├── docs/{fontes,metodologia,decisoes,operacao}.md
└── tests/ (fixtures reais e malformadas)
```

## Material de demonstração e LinkedIn

- `docs/linkedin_rascunho.md` — rascunho factual para o Pedro revisar (não publicado).
- Prints reais: gerar localmente com o dashboard aberto (`streamlit run app.py`) e
  salvar em `docs/`; o README referencia o link público quando publicado.

## Licença

MIT apenas para o código próprio. Dados seguem a licença de cada fonte, com atribuição.
