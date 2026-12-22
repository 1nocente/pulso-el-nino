<p align="center">
  <img src="docs/assets/banner.webp" alt="Pulso El Niño — NOC do clima e da energia do Brasil" width="100%">
</p>

<div align="center">

### Um NOC para o clima e a energia do Brasil

Observatório público que acompanha o ENSO — El Niño, La Niña e neutralidade — e os sinais que ele deixa no Brasil: chuva, seca, calor, fogo e energia. Com a disciplina de um centro de operações: **cada número tem fonte, data, método e estado de saúde da coleta**.

[![Dashboard ao vivo](https://img.shields.io/badge/🌐_Dashboard_ao_vivo-Streamlit-FF4B4B?style=for-the-badge)](https://pulso-el-nino.streamlit.app/)
[![Testes](https://github.com/1nocente/pulso-el-nino/actions/workflows/testes.yml/badge.svg)](https://github.com/1nocente/pulso-el-nino/actions/workflows/testes.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Custo zero](https://img.shields.io/badge/infraestrutura-R%24_0%2Fmês-2f9e44)
![Licença MIT](https://img.shields.io/badge/código-MIT-blue)

**[Abrir o dashboard](https://pulso-el-nino.streamlit.app/)** · [Metodologia](docs/metodologia.md) · [Fontes](docs/fontes.md) · [Operação](docs/operacao.md) · [Decisões](docs/decisoes.md)

</div>

> ⚠️ **Projeto experimental de portfólio. Não é alerta oficial** e não substitui NOAA/CPC, CPTEC/INPE, INMET, CEMADEN, Defesa Civil ou ONS. Correlação não é causalidade.

## A pergunta

> Quando o El Niño — ou a La Niña — aperta, o que acontece com o clima e a energia do Brasil? E dá para antecipar o risco com evidências, sem inventar número?

O Pulso El Niño nasceu juntando duas coisas: monitoramento em NOC e Ciência de Dados. Em vez de só desenhar gráfico bonito, ele trata dado climático como um sistema em produção: coleta agendada, contrato de qualidade, saúde de cada fonte, incidente técnico separado de episódio ambiental e limitação escrita na tela.

## O que dá para ver no dashboard

| Página | O que mostra |
|---|---|
| **Visão geral** | RONI vigente, fase do ENSO, cobertura das cidades e saúde das fontes |
| **Brasil agora** | Tempo presente buscado ao vivo em 15 capitais-sentinela e avisos oficiais vigentes do INMET, com cache curto, fallback rotulado e badge de frescor |
| **Monitor ENSO** | RONI, ONI e anomalias semanais do Pacífico, com episódios pela regra da NOAA |
| **Monitor Brasil** | Chuva e temperatura das 15 cidades, anomalias, percentis e mapa |
| **Inteligência ambiental** | Índice experimental explicável, SPI experimental e correlação ENSO × chuva |
| **Energia** | Energia armazenada e afluente por subsistema do SIN, dados do ONS |
| **Centro de incidentes** | Focos de calor do INPE e episódios ambientais observados |
| **Observabilidade dos dados** | Saúde, frescor e histórico de execução de cada coleta |
| **Laboratório ML** | Backtest honesto: o modelo venceu o baseline? Por quanto? |
| **Metodologia e fontes** | Como cada número é calculado e de onde ele vem |

## Destaques técnicos

- **ENSO sem chute:** episódios detectados pela regra oficial da NOAA — cinco sobreposições consecutivas além de ±0,5 °C. Limiar atingido não é vendido como episódio confirmado.
- **Saúde de fonte com quatro datas:** referência, fim do período, publicação esperada e última coleta. É isso que impede um índice mensal saudável de aparecer como “atrasado”.
- **Índice que sabe dizer “não sei”:** o índice experimental só calcula com cobertura mínima e componentes essenciais. Sem dado suficiente, ele mostra `DADOS_INSUFICIENTES` — nunca verde por acidente.
- **SPI experimental, rotulado como experimental:** Gamma ajustada por mês final do acumulado, com amostra mínima por mês e climatologia 1991–2020. Ainda não validado contra o produto do CHC, então não é chamado de SPI oficial.
- **ML sem vazamento temporal:** o backtest usa apenas o RONI que já estava publicado na data de origem, padronização ajustada só no treino e baseline expansivo. Resultado atual: ganho marginal de cerca de 0,5% em MAE, R² próximo de zero. **Experimento não promovido** — resultado negativo também é resultado.
- **Incidente técnico ≠ episódio ambiental:** falha de coleta é problema do sistema; chuva extrema medida é observação do mundo. O painel não mistura os dois.
- **Boletim determinístico:** resumo semanal por template, sem depender de LLM nem de chave de API.

## Stack

<div align="center">

![Python](https://img.shields.io/badge/Python_3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white)
![SciPy](https://img.shields.io/badge/SciPy-8CAAE6?style=for-the-badge&logo=scipy&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white)

![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-3F4F75?style=for-the-badge&logo=plotly&logoColor=white)
![Apache Parquet](https://img.shields.io/badge/Apache_Parquet-50ABF1?style=for-the-badge&logo=apacheparquet&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)

</div>

| Camada | Tecnologias | Papel no sistema |
|---|---|---|
| **Coleta** | Python, Requests, Rasterio | Consome APIs e arquivos das fontes oficiais, incluindo agregação dos rasters CHIRPS |
| **Dados** | pandas, NumPy, PyArrow, Parquet | Limpeza, contratos, séries históricas e tabelas tratadas versionadas |
| **Análise** | SciPy, scikit-learn | Anomalias, SPI experimental, correlação com defasagem e backtest de ML |
| **Visualização** | Streamlit, Plotly | Dashboard público com 10 páginas, mapas e gráficos interativos |
| **Automação** | GitHub Actions | Coletas agendadas, reconstrução dos dados, boletim e testes |
| **Qualidade** | pytest | Testes com fixtures reais e malformadas, contratos e regras de frescor |
| **Publicação** | Streamlit Community Cloud | Dashboard público sem custo de infraestrutura |

## Arquitetura

```mermaid
flowchart LR
    A[Fontes oficiais<br/>NOAA · Open-Meteo · ONS<br/>INPE · CHIRPS · INMET] --> B[GitHub Actions<br/>coleta agendada]
    B --> C[Snapshots brutos<br/>com hash e manifesto]
    C --> D[Contratos e testes<br/>pytest]
    D --> E[Tabelas tratadas<br/>Parquet]
    E --> F[Análise<br/>anomalia · índice · SPI<br/>correlação · ML]
    F --> G[Dashboard Streamlit<br/>10 páginas em pt-BR]
    F --> H[Boletim semanal]
    B -. frescor e falhas .-> I[Saúde das coletas<br/>observabilidade NOC]
    I --> G
```

Tudo roda em nuvem gratuita: GitHub Actions coleta e testa, o repositório guarda os dados tratados em Parquet e o Streamlit Community Cloud publica o dashboard. Sem cartão, sem chave de API e sem LLM obrigatório. Os limites dos planos gratuitos podem mudar; o desenho não promete gratuidade perpétua nem disponibilidade 24/7.

## Fontes de dados

| Fonte | Uso no projeto | Licença |
|---|---|---|
| [NOAA/CPC](https://www.cpc.ncep.noaa.gov/) | RONI, ONI e anomalias semanais do Niño | Domínio público |
| [Open-Meteo](https://open-meteo.com/) | Chuva, temperatura, reanálise e tempo presente das 15 cidades | CC BY 4.0 |
| [ONS Dados Abertos](https://dados.ons.org.br/) | Energia armazenada e afluente por subsistema | CC-BY |
| [INPE Queimadas](https://terrabrasilis.dpi.inpe.br/queimadas/) | Focos de calor diários por estado e bioma | Atribuição INPE |
| [CHIRPS v3.0](https://www.chc.ucsb.edu/data/chirps) | Chuva mensal de longo prazo para SPI e correlação | CC BY 4.0 |
| [INMET](https://portal.inmet.gov.br/) | Avisos meteorológicos oficiais vigentes, via RSS | Domínio público |

Detalhes, cadências e limitações de cada fonte estão em [`docs/fontes.md`](docs/fontes.md). Rasters brutos do CHIRPS nunca são versionados: o pipeline agrega por cidade e descarta o raster.

## Como rodar localmente

Requer Python 3.12.

```bash
git clone https://github.com/1nocente/pulso-el-nino.git
cd pulso-el-nino

pip install -r requirements.txt -r requirements-coleta.txt -r requirements-dev.txt

python scripts/coletar.py todas   # coleta real das fontes
python scripts/reconstruir.py     # derivados, saúde, índice e boletim
python -m pytest -q               # suíte de testes
streamlit run app.py              # dashboard local
```

Os requirements são separados por uso: `requirements.txt` para o app, `requirements-coleta.txt` para os pipelines e `requirements-dev.txt` para desenvolvimento e testes.

## Estrutura do repositório

```text
pulso-el-nino/
├── app.py                    # dashboard Streamlit, 10 páginas
├── src/pulso/
│   ├── fontes/               # NOAA, Open-Meteo, ONS, INPE, INMET, CHIRPS
│   ├── analise.py            # anomalia, SPI, correlação, episódios ENSO
│   ├── indice.py             # índice experimental e motivos
│   ├── qualidade.py          # contratos, saúde e frescor das coletas
│   ├── incidentes.py         # episódios técnicos e ambientais
│   ├── resumo.py             # boletim semanal determinístico
│   ├── armazenamento.py      # snapshots, manifesto, Parquet e retenção
│   └── cidades.py            # 15 cidades-sentinela
├── scripts/
│   ├── coletar.py            # CLI de coleta por fonte
│   └── reconstruir.py        # derivados, saúde, índice e boletim
├── data/
│   ├── bruto/                # snapshots pequenos e manifestos
│   └── tratado/              # tabelas Parquet consumidas pelo app
├── docs/                     # fontes, metodologia, operação e decisões
└── tests/                    # fixtures reais e malformadas
```

## Limitações, sem maquiagem

- **Não é alerta oficial.** Para risco real, siga INMET, Defesa Civil e os órgãos competentes.
- **15 cidades-sentinela não representam o Brasil inteiro.** São marcadores pontuais, sem interpolação para o território.
- **Open-Meteo é modelo/reanálise, não estação oficial.** O tempo presente é leitura de modelo para um ponto, e a reanálise ERA5 tem latência esperada de cerca de cinco dias — a data da última observação fica explícita na página.
- **Foco de calor não é incêndio confirmado** nem área queimada. Só dias completos entram nos rankings; o dia corrente é marcado como parcial.
- **Energia armazenada não mede apagão.** EAR e ENA descrevem o sistema elétrico, não a experiência do consumidor.
- **Nenhum modelo preditivo foi promovido.** O laboratório de ML existe para testar com rigor, inclusive quando a resposta é “não venceu o bastante”.
- **Cron não é SLA e dashboard gratuito hiberna.** GitHub Actions pode atrasar e o Streamlit Community Cloud pode dormir após inatividade.
- **Valores recentes podem ser revisados pelas fontes.** Snapshots e manifestos preservam o que foi coletado e quando.

## Roadmap

- [ ] Validar o SPI experimental contra o produto do CHC
- [ ] Adicionar prints e um tour visual do dashboard neste README
- [ ] Avaliar novas fontes somente após prova de viabilidade: estações do INMET, ANA, CEMADEN e NASA GPM
- [ ] Publicar um boletim de exemplo gerado a partir de dados reais

## Autor

Feito por **Pedro Inocente**, analista de monitoramento NOC e estudante de Ciência de Dados na FIAP.

- GitHub: [@1nocente](https://github.com/1nocente)
- LinkedIn: [Pedro Inocente](https://www.linkedin.com/in/pedroinocente/)

## Licença

Código próprio sob licença MIT. Os dados seguem a licença de cada fonte, com a atribuição indicada em [`docs/fontes.md`](docs/fontes.md).
