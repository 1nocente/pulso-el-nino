# Decisões — Pulso El Niño

Registro das decisões tomadas (ADR leve). Onde houver divergência com planos
anteriores, **este documento (e o blueprint v2.0) vence**.

| Tema | Decisão final | Por quê |
|---|---|---|
| Nome | **Pulso El Niño** (pt-BR) | Identidade do Pedro, português, marca "Pulso" reaproveitável |
| Frontend MVP | **Streamlit** | Pedro já usa; zero custo; rápido de publicar. React+TS só como v2 opcional após MVP validado |
| Banco MVP | **Parquet versionado no repo** | Sem serviço externo, sem segredo, reproduzível. DuckDB lê Parquet se precisar |
| Hospedagem | **Streamlit Community Cloud** | Gratuito para app público; documentar hibernação |
| Coleta | **GitHub Actions agendado** | Gratuito em repo público; cron não é SLA e pode atrasar |
| Clima Brasil MVP | **Open-Meteo** (previsão + arquivo ERA5) em 15 cidades-sentinela | Sem chave, uso não comercial; é modelo/reanálise, rotulado como tal |
| Chuva histórica longa | **CHIRPS v3.0 conectado** (só agregado por cidade; raster nunca vai ao repo) | 30 anos, 15 cidades, 359 meses; SPI experimental e correlação |
| Estações reais | **INMET** condicional | Dado bruto com falhas e acesso a verificar; não bloquear o MVP |
| Satélite chuva | **NASA GPM IMERG** opcional | Cadastro/latência a verificar; secundário |
| Energia | **ONS** (EAR/ENA por subsistema) no MVP | Aberto, diário, direto ao ponto; EAR/ENA não medem apagão |
| Fogo | **INPE Queimadas** (viável — integrado) | Foco de calor não é incêndio confirmado nem área queimada |
| Digital/streaming | **Laboratório separado** | Homepage externa não é sensor da infraestrutura brasileira |
| Score de risco | **Depois dos descritivos**, experimental e explicável | Não publicar score não validado como probabilidade oficial |
| ML | **Baseline primeiro**; modelo só se vencer baseline em backtest cronológico | Resultado negativo publicado vale mais que métrica inflada |
| LLM | Opcional, gratuito, só resume evidências; **template é o caminho principal** | Sistema nunca depende de chave ou tier instável |
| Licença | **MIT apenas para código próprio** | Dados seguem licença de cada fonte, com atribuição |

## O que NÃO fazer (decidido)

Kafka, Kubernetes, microsserviços, Redis, React no MVP, Supabase no MVP, baixar
arquivo global gigante, guardar raster bruto no repo, prometer "tempo real" para
dado mensal, chamar índice heurístico de probabilidade de enchente/incêndio/apagão.

## Decisões técnicas tomadas durante a execução

- **Tolerância de atraso por cadência** (`src/pulso/qualidade.py`): fontes mensais da
  NOAA (RONI/ONI) toleram 60 dias (defasagem típica ~30–60 d); semanal 10 d; Open-Meteo
  (reanálise ERA5) 8 d; ONS 3 d; INPE 3 d. Fonte mensal atrasada um dia **não** fica
  indisponível.
- **Incidente técnico automático** só quando o estado é `DEGRADADO` (evita ruído de
  atraso esperado de reanálise). Severidade escala com atraso/cadência.
- **Índice por cidade** (`chuva_intensa`, `seca_calor_fogo`) fica `DADOS_INSUFICIENTES`:
  a janela de reanálise tem ~40 dias, sem 30 dias completos nem histórico de 365 dias
  para percentil/p95 — comportamento correto (nunca verde). O score de dias quentes foi
  corrigido (fração observada ÷ 5% esperado), sem a divisão pela própria contagem.
- **Saúde NOC** usa 4 datas e mede atraso desde a publicação esperada; RONI de SON/2026
  em 22/12/2026 é SAUDAVEL. CHIRPS entrou na saúde das fontes.
- **Retenção** aplicada em `reconstruir.py` (INPE 30 d, previsões 5 emissões, execuções
  180 d, manifesto 1 linha/arquivo) e derivadas substituídas por inteiro.
- **Snapshot bruto**: fontes pequenas (NOAA, ONS anual, INPE diário) em `data/bruto/`
  com `manifesto.jsonl` (sha256, url, timestamp, bytes). Reanálise Open-Meteo só em
  tratado (não guardamos HTML/páginas digitais).
- **Sem Supabase/React** no MVP; critério para v2: MVP estável ≥ 30 dias, necessidade
  demonstrada, custo zero revalidado com RLS/secrets desenhados antes do código.
