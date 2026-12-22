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
| Chuva histórica longa | **CHIRPS** condicional (fase científica) | Excelente para SPI/histórico, mas raster pesado: só agregados, após viabilidade |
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
- **Índice `seca_calor_fogo` por cidade** fica `DADOS_INSUFICIENTES` porque o fogo é
  por estado e a janela de chuva é curta — comportamento correto (nunca verde).
- **Correlação com defasagem** fica com `n_suficiente=False` no MVP (janela curta);
  entra com série longa (CHIRPS) sem mudar o código.
- **Snapshot bruto**: fontes pequenas (NOAA, ONS anual, INPE diário) em `data/bruto/`
  com `manifesto.jsonl` (sha256, url, timestamp, bytes). Reanálise Open-Meteo só em
  tratado (não guardamos HTML/páginas digitais).
- **Sem Supabase/React** no MVP; critério para v2: MVP estável ≥ 30 dias, necessidade
  demonstrada, custo zero revalidado com RLS/secrets desenhados antes do código.
