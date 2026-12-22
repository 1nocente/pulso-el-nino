# Operação — Pulso El Niño (runbooks NOC)

## Arquitetura

```text
Fontes oficiais → GitHub Actions (coleta) → snapshots brutos versionados (data/bruto + manifesto)
→ contratos + testes (pytest) → tabelas tratadas (Parquet em data/tratado)
→ análise (anomalia, índice, correlação) → Streamlit (app.py) + boletim (data/tratado/boletim_semanal.md)
Falhas e frescor ─────────────────────────→ saúde das coletas (saude_fontes) + incidentes
```

- Separado: coleta (`scripts/coletar.py`), validação (`src/pulso/qualidade.py`),
  transformação/reconstrução (`scripts/reconstruir.py`), análise (`src/pulso/analise.py`,
  `indice.py`), apresentação (`app.py`). Nenhuma transformação pesada na UI.
- Publicador serializado: workflows usam `concurrency: publicador-dados` (um escreve por vez).
- Escrita atômica (tmp + replace) e idempotente (chave natural, `drop_duplicates`).
- Rodar testes **antes** do commit de dados.

## Comandos

```bash
pip install -r requirements.txt -r requirements-coleta.txt -r requirements-dev.txt
python scripts/coletar.py todas          # coleta todas as fontes (snapshot + tratado + execução)
python scripts/coletar.py noaa            # só NOAA (RONI/ONI/semanal)
python scripts/coletar.py open_meteo --sem-historico   # só previsão + tempo presente (economiza chamadas)
python scripts/coletar.py inmet           # avisos vigentes/recentes do INMET (RSS)
python scripts/reconstruir.py             # snapshots/tratados → derivados + saúde + índice + boletim
python -m pytest -q                       # testes offline (fixtures reais e malformadas)
streamlit run app.py                      # dashboard local
```

## Saúde das fontes (estado NOC)

Estados: `SAUDAVEL`, `ATRASADO`, `DEGRADADO`, `INDISPONIVEL`, `DESCONHECIDO`.
Calculados por **cadência esperada** (não por um limiar único):

| Fonte | Cadência | Defasagem de publicação | Tolerância | Notas |
|---|---|---|---|---|
| noaa_roni | 31 d | fim do trimestre + 15 d | 45 d | rótulo = mês central (SON/2026 = 2026-10) |
| noaa_oni | 31 d | fim do trimestre + 15 d | 45 d | idem |
| noaa_semanal | 7 d | +4 d | 4 d | publica com ~3–5 d |
| open_meteo | 1 d | +5 d | 4 d | reanálise ERA5 ~5 d |
| ons | 1 d | +1 d | 2 d | publica D+1 |
| inpe_queimadas | 1 d | +1 d | 2 d | só dias completos |
| chirps_v3 | 31 d | fim do mês + 35 d | 15 d | mensal, produto final |

**Quatro datas separadas** por fonte (`saude_fontes`): `referencia` (período do dado),
`fim_periodo`, `publicacao_esperada` (fim + defasagem) e `ultima_coleta_utc` (quando a
coleta rodou com sucesso). O atraso é medido desde a **publicação esperada** — não desde
o início do período. Assim o RONI de SON/2026 consultado em 22/12/2026 tem atraso de
37 d (limite 45 d) e fica `SAUDAVEL`, nunca `ATRASADO`.

Regra: atraso ≤ tolerância → `SAUDAVEL`; ≤ 2× → `ATRASADO`; > 2× → `DEGRADADO`;
sem sucesso recente → `INDISPONIVEL`.

## Severidades

| Severidade | Definição |
|---|---|
| `INFO` | atraso ≤ 10% da cadência; sem impacto |
| `BAIXA` | atraso ≤ 30% da cadência |
| `MEDIA` | atraso ≤ 60% ou 1 falha de coleta |
| `ALTA` | atraso ≤ 100% ou 2–3 falhas de coleta |
| `CRITICA` | atraso > cadência ou > 3 falhas consecutivas |

Fonte mensal atrasada 1 dia é `INFO`, nunca `CRITICA`.

## Incidentes

- **Técnico** (infraestrutura de dados): fonte atrasada/indisponível, pipeline falhou,
  dado malformado, rejeição acima do limiar, armazenamento perto do limite.
- **Ambiental** (episódio observado, não desastre confirmado): ex.: chuva extrema.
  Detectado com **histerese** (`entra`/`sai`), **deduplicação** (um episódio enquanto
  persiste) e **recuperação** registrada. Exemplo: falha de coleta do INMET é técnico;
  chuva muito alta medida é ambiental. Nunca confundir.

## Runbook: fonte falhou

1. Ver `data/tratado/execucoes_pipeline.parquet` (status, erro_codigo, erro_resumo).
2. Rodar `python scripts/coletar.py <fonte>` manualmente (workflow tem `workflow_dispatch`).
3. Se persistir, o último snapshot válido em `data/bruto/` é preservado; o painel
   degrada com aviso e não inventa substituto.
4. Registrar incidente técnico (id, fonte, severidade, detecção, descrição, resolução).

## Runbook: dados revisados pela fonte

- NOAA revisa valores recentes. O snapshot bruto tem hash no `manifesto.jsonl`; a
  tabela tratada mantém a versão mais recente por chave (revisão preservada no bruto).
- Não apagar evidências automaticamente.

## Branch padrão e dependências

- Branch padrão: **main** (existe `master` alinhada no mesmo commit por compatibilidade).
  Todos os workflows rodam em `main` e `master`; os jobs de coleta fazem `ref: main`.
- Dependências separadas:
  - `requirements.txt` — app Streamlit (é o arquivo que o Streamlit Community Cloud lê);
  - `requirements-coleta.txt` — pipelines (inclui scikit-learn, requests, rasterio);
  - `requirements-dev.txt` — testes (inclui `-r requirements.txt` e `-r requirements-coleta.txt`).
- `statsmodels` foi removido (nenhum import no app, nos scripts ou nos testes).
- `.gitattributes` fixa `* text=auto eol=lf` (evita ruído de CRLF entre Windows e CI).
- Instalação limpa validada em **Python 3.12.10** (venv novo, pacotes reais do PyPI:
  streamlit 1.68.0, scikit-learn 1.10.0, rasterio 1.5.2) e em Python 3.13 local.

## Retenção (crescimento controlado do repositório)

Implementada em `src/pulso/armazenamento.py::aplicar_retencao` (rodada a cada
`reconstruir.py`):

| Item | Regra | Estimativa |
|---|---|---|
| Snapshots brutos INPE (CSV diário) | mantém 30 dias | ~0,8 MB/dia → ~24 MB estável (não cresce) |
| Manifesto (`manifesto.jsonl`) | 1 linha por arquivo (hash mais recente), máx. 2.000 linhas/fonte | ~0,5 MB/fonte |
| Previsões (`previsao_cidade_dia`) | 5 últimas emissões | ~10 KB |
| Execuções (`execucoes_pipeline`) | 180 dias | ~2 KB/dia |
| Tabelas derivadas | substituídas por inteiro (não acumulam) | estável |
| CHIRPS | só agregado (raster nunca é guardado) | ~50 KB/30 anos |

**Crescimento estimado por ano:** snapshots INPE em regime estável (~24 MB), NOAA/ONS
(~1 MB), manifesto (~2 MB), tratados (~1 MB) → **≈ 25–30 MB/ano** em regime, muito abaixo
do limite interno de 500 MB de dados / 1 GB de repositório.

## O que o repositório guarda (e o que não guarda)

- **Versionado:** apenas tabelas **processadas em Parquet** (`data/tratado/*.parquet`), o
  boletim em Markdown e os **snapshots brutos pequenos** (NOAA ASCII, ONS CSV, INPE CSV
  recente, JSON de previsão).
- **Rasters brutos do CHIRPS nunca são versionados:** o pipeline baixa o TIF mensal
  (1720×1900, ~1,5 MB), agrega por cidade (pixel + vizinhança 3×3) e **descarta o
  raster**; no repositório fica só `chuva_mensal_chirps.parquet` (~50 KB para 30 anos).
  Assim o Git não é inflado e a licença CC BY 4.0 é respeitada com atribuição.
- **Nada de `__pycache__`, `.pytest_cache`, `.env` ou CSVs órfãos:** estão no `.gitignore`
  e são removidos antes de cada commit (teste `test_sem_cache_versionado`).
- O tamanho em regime é **≈ 25–30 MB/ano** (ver tabela de retenção acima), dentro do
  limite interno de 500 MB de dados / 1 GB de repositório.

## Limites internos e custo zero

- Limites internos propostos (não são cotas oficiais): **500 MB de dados** e **1 GB de
  repositório**. Medir chamadas, duração e armazenamento; revisar antes de exceder.
- Open-Meteo: ~10.000 chamadas/dia, 5.000/hora, 600/minuto. A coleta diária usa ~30
  chamadas (15 previsão + 15 arquivo). Muito abaixo do limite.
- GitHub Actions: gratuito em repo público. Cron **não é SLA**; repositórios com pouca
  atividade podem ter workflows agendados desativados por inatividade.
- Streamlit Community Cloud: app público gratuito; **hiberna** após inatividade e acorda
  ao receber visita. Não é 24/7.
- Se um serviço sair do gratuito ou estourar cota: degradar com elegância ou adiar a
  integração; **nunca** ativar plano pago silenciosamente.

## Segurança

- Sem segredo no código; `.env.example` sem valores reais. Segredos só em secrets da
  plataforma, acesso mínimo, rotação documentada.
- Coletor não persiste credenciais nem headers sensíveis.
- Sistema funciona sem LLM e sem chave.

## "Ao vivo" com honestidade

Mostrar instante da observação, da coleta e do processamento, idade do dado e
cadência esperada. Usar "última observação disponível". Nunca fabricar tempo real a
partir de histórico. Índice mensal nunca é apresentado como métrica "ao vivo".

### Página "Brasil agora" — busca ao vivo, cache e fallback

- `_busca_open_meteo_current` e `_busca_inmet_rss` consultam a fonte **ao vivo**
  (`urllib.request`, timeout `TIMEOUT_REDE_S = 5 s`) e ficam em `@st.cache_data(ttl=120)`.
- Resposta ao vivo na hora → badge `AO VIVO` (verde); resposta ainda no cache de 2 min →
  `CACHE (X min)` (verde).
- Chamada falhou / estourou o timeout → cai no Parquet local
  (`clima_agora_cidade.parquet`, `inmet_avisos.parquet`) com badge âmbar
  `FALLBACK (última leitura: HH:MM - X min atrás)`. Dado antigo **nunca** é rotulado como
  tempo real.
- Observabilidade: `atraso_exibido_dias` = `max(0, atraso_dias)` — CHIRPS com −12 dias
  aparece como `0 d · Em dia (próxima publicação esperada em 04/01/2027)`. A tabela
  `saude_fontes` tem 1 linha por fonte (deduplicada) e o manifesto deduplica
  `fonte+arquivo+timestamp`.
- Monitor Brasil / Inteligência ambiental: legenda `Última data disponível: DD/MM/AAAA
  (latência esperada de 5 dias da reanálise ERA5 — ECMWF/Copernicus)`; mapa do Monitor
  Brasil centrado em `{"lat": -15.0, "lon": -52.0}` com `zoom=3.4`.

### Página "Brasil agora" — frescor e tolerâncias

`pulso.qualidade.estado_frescor(fonte, emitido_em_utc, coletado_em_utc, agora)`:

| Fonte | Tolerância para `AO VIVO` | Fora disso |
|---|---|---|
| `open_meteo_current` (tempo presente) | < 15 min desde a coleta | `DESATUALIZADO` (mostra há quanto tempo) |
| `inmet_avisos` (feed RSS) | < 5 min desde a coleta | `DESATUALIZADO` |
| sem leitura | — | `SEM_DADO` |

- Cache curto no app: `st.cache_data(ttl=120)` para o tempo presente e `ttl=180` para o
  INMET (2–3 min, compartilhado no processo do Streamlit).
- Cada card exibe **emitido pela fonte em**, **válido até** e **coletado pelo sistema em**
  (convertidos para BRT na tela; guardados em UTC).
- Sem avisos vigentes → mensagem "Sem avisos vigentes na fonte oficial", que **não** é
  afirmação de risco zero.
- Tempo presente = modelo numérico (Open-Meteo `current`), **não** reanálise; 15 marcadores
  pontuais, sem interpolação do território.
- Avisos do INMET: texto, severidade e áreas **como a fonte publica** — o projeto não cria
  nem edita alertas. Vigência derivada de `inicio_utc <= agora < fim_utc`.
- IDAP: seção própria; sem endpoint público validado, o estado é vazio explícito (nada
  inventado). Quando houver canal validado, mostra o canal informado pela fonte (Cell
  Broadcast, SMS...) e deixa claro que é cadastro oficial, não interceptação de sinal.

## Sistema visual do dashboard (redesign NOC)

Tema escuro oficial em `.streamlit/config.toml` (azul-marinho `#07111f`, superfícies `#0f1e33`,
laranja `#ff5a2b` para calor/El Niño, ciano `#35c8ff` para monitoramento) e **um único bloco de
CSS** em `src/pulso/ui_tema.py` (`ui_tema.css()`), aplicado uma vez no topo do `app.py`.

Componentes reutilizáveis (em `ui_tema.py`): `kpi()` (card de KPI), `selo()` / `selo_status()`
(selos de status com ícone + texto), `secao()` (cabeçalho de seção), `estado_vazio()` (card de
estado vazio/erro), `layout_noc()` (tema Plotly aplicado a qualquer figura) e `banner_data_uri()`
(banner WebP embutido em base64 — não depende de rede; nada de imagem externa).

Regras do redesign:

- o redesign é **só moldura**: nenhum cálculo, número, fonte ou regra de frescor foi alterado;
- `COR_FASE`, `COR_ESTADO`, `COR_RISCO` e `COR_FRESCOR` vêm de `ui_tema` (paleta única);
- selos e cores seguem o mesmo semáforo em todas as páginas: verde ok/atualizado, âmbar atenção,
  vermelho crítico; `DADOS_INSUFICIENTES` é cinza e nunca verde;
- cor nunca é o único sinal: todo selo leva texto (e um ícone discreto);
- o CSS usa seletor `.noc-hero.pulso-hero` para não colidir com regras nativas do Streamlit;
- `ui_tema.VERSION` entra no `<style id="pulso-css-N">` como cache-busting entre deploys;
- gráficos Plotly: fundo transparente, grade discreta, fonte do sistema (sem fonte externa paga);
- mapa do Brasil com `zoom=3.4` e centro `(-15, -52)` nas duas páginas com mapa.
