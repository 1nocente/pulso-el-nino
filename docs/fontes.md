# Registro de fontes — Pulso El Niño

Toda fonte é verificada ao vivo antes de integrar (Fase 0). Este documento é a
fonte da verdade sobre o que está conectado, com amostras reais em
`data/bruto/` (hash no `manifesto.jsonl`) e fixtures em `tests/fixtures/`.

**Última verificação ao vivo: 2026-12-22 (UTC).** Ambientes de CI podem mudar
cotas/termos; revalidar ao atualizar dependências.

## Matriz de fontes do MVP

| # | Instituição | Dataset | URL oficial | Tipo de dado | Cobertura | Cadência | Latência observada | Formato | Unidade | Licença/termos | Atribuição | Autenticação | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | NOAA/CPC | RONI | `https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt` | Índice ENSO relativo (oficial atual) | 1950–presente (mensal) | mensal | defasagem ~1–2 meses | ASCII (colunas SEAS YR ANOM) | °C | domínio público (US Gov) | NOAA/CPC | nenhuma | **CONECTADO** |
| 2 | NOAA/CPC | ONI | `https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt` | Índice ENSO base 30 anos (comparação) | 1950–presente | mensal | ~1–2 meses | ASCII (SEAS YR TOTAL ANOM) | °C | domínio público | NOAA/CPC | nenhuma | **CONECTADO** |
| 3 | NOAA/CPC | Semanal Niño | `https://www.cpc.ncep.noaa.gov/data/indices/wksst9120.for` | SST/SSTA Niño 1+2, 3, 3.4, 4 | 1981–presente (semanal) | semanal | ~3–5 dias | texto largura fixa | °C | domínio público | NOAA/CPC | nenhuma | **CONECTADO** |
| 4 | Open-Meteo | Forecast API | `https://api.open-meteo.com/v1/forecast` | Previsão diária (modelo) | global, ~16 dias | diária | tempo real (modelo) | JSON | mm, °C | CC BY 4.0 (uso não comercial) | Open-Meteo.com | nenhuma | **CONECTADO** |
| 5 | Open-Meteo | Archive API (ERA5) | `https://archive-api.open-meteo.com/v1/archive` | Reanálise histórica | 1940–presente | sob demanda | ~5 dias | JSON | mm, °C | CC BY 4.0 | Open-Meteo.com / Copernicus ERA5 | nenhuma | **CONECTADO** |
| 6 | ONS | EAR Diário por Subsistema | `https://dados.ons.org.br/dataset/ear-diario-por-subsistema` (CKAN) → S3 `EAR_DIARIO_SUBSISTEMA_AAAA.csv` | Energia Armazenada por subsistema | 2000–presente | diária | D+1 | CSV (`;`) | % e MWmês | CC-BY | ONS Dados Abertos | nenhuma | **CONECTADO** |
| 7 | ONS | ENA Diário por Subsistema | `https://dados.ons.org.br/dataset/ena-diario-por-subsistema` → S3 `ENA_DIARIO_SUBSISTEMA_AAAA.csv` | Energia Natural Afluente | 2000–presente | diária | D+1 | CSV (`;`) | MWmed e % MLT | CC-BY | ONS Dados Abertos | nenhuma | **CONECTADO** |
| 8 | INPE | Queimadas — focos diários | `https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/focos_diario_br_AAAAMMDD.csv` | Focos de calor (pixel de satélite) | diária, por dia | diária | ~1–2 dias | CSV | contagem de focos | atribuição INPE | INPE Queimadas | nenhuma | **CONECTADO** |
| 9 | Climate Hazards Center (UCSB) | CHIRPS v3.0 mensal — recorte América Latina | `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/latam/tifs/chirps-v3.0.AAAA.MM.tif` | Chuva mensal 0,05° (satélite + estações) | 1981–presente (latam) | mensal | ~3–4 semanas (final) | GeoTIFF float32 (1720×1900, EPSG:4326) | mm/mês | CC BY 4.0 | Climate Hazards Center, UCSB — CHIRPS v3.0 | nenhuma | **CONECTADO (agregado por cidade)** |

### CHIRPS v3.0 (chuva longa) — verificação ao vivo 2026-12-22

- Índice: `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/latam/tifs/` (HTTP 200; 554 entradas).
- Último mês: **2026.11** (preliminar; final ~3ª semana do mês seguinte). Baixado 2026-12-22.
- **Regra cumprida:** o raster nunca é guardado no repo. O coletor lê o GeoTIFF em memória/temp,
  extrai a chuva de cada cidade-sentinela (pixel + vizinhança 3×3, mediana), descarta o arquivo
  e versiona só o agregado (`data/tratado/chuva_mensal_chirps.parquet`, ~28 KB para 30 anos × 15 cidades).
- Coletado: **1997-01 a 2026-11, 359 meses, 15 cidades (5.385 linhas)**, sem lacunas.
- O servidor aplica **HTTP 429** com downloads rápidos → coletor pausa entre downloads e é incremental.
- Atribuição obrigatória: "Climate Hazards Center, UCSB — CHIRPS v3.0 (CC BY 4.0)".
- Série usada para o **SPI Experimental** (Gamma por mês final, amostra ≥ 20 anos/mês),
  climatologia 1991–2020, anomalia mensal, correlação com defasagem (30 anos) e backtest
  do laboratório ML.
- **Status do SPI:** experimental — não validado contra o produto do CHC; não é chamado
  de SPI oficial.

### Notas de verificação (o que foi efetivamente testado)

- **NOAA (3 arquivos):** HTTP 200 em 2026-12-22. RONI tem 922 linhas (1950-01 → 2026-10, último +2,15 °C);
  ONI tem 922 linhas; semanal tem 2.364 semanas (4 regiões), última semana 2026-12-16.
  Valores revisáveis pela NOAA → snapshot bruto + manifesto (hash) preservam revisões.
- **Open-Meteo:** Forecast retornou 7 dias; Archive retornou série diária (ERA5). A API ajusta o
  ponto ao pixel do modelo (ex.: SP pedido -23.55/-46.63 → retornou -23.51/-46.61): documentado.
- **ONS:** catálogo CKAN (`package_show`) HTTP 200; CSV EAR/ENA 2026 com 1.416 linhas cada
  (4 subsistemas × 354 dias, até 2026-12-20). Dicionário JSON confirma colunas e unidades.
  Subsistemas: `NE, N, SE, S` (SIN) — **não** copiar para as 5 regiões do IBGE.
- **INPE:** HTTP 200 para `20261220` e `20261221`; CSV 2026-12-20 com 5.268 focos, 26 estados,
  6 biomas, 8 satélites. Campo `-999` em `numero_dias_sem_chuva` é sentinela de ausente.
  Coleta 2026-12-22 trouxe 2026-12-21 (7.381 focos) e 2026-12-22 (489 focos — dia ainda
  em andamento, dado parcial: não comparar diretamente com dia completo).

### INMET — avisos meteorológicos (RSS) e tempo presente Open-Meteo `current` (verificação ao vivo 2026-12-22)

- **INMET avisos (RSS):** `https://apiprevmet3.inmet.gov.br/avisos/rss` — HTTP 200, 173.887 bytes,
  XML RSS 2.0, `<copyright>public domain</copyright>`, idioma pt-BR. 89 `<item>` na coleta de
  2026-12-22; campos por item: `title` ("Aviso de <Evento>. Severidade Grau: <Severidade>"),
  `link`, `description` (CDATA com tabela HTML: Status, Evento, Severidade, Início, Fim,
  Descrição, Área, Link Gráfico), `pubDate`, `guid`. Severidades observadas: *Perigo Potencial*,
  *Perigo*, *Grande Perigo* (mantidas como a fonte escreve). Datas no feed em UTC
  (`2026-12-22 09:00:00.0`); a página pública `https://avisos.inmet.gov.br/<id>` mostra o aviso.
  O feed traz avisos **vigentes e recentes** — a vigência é derivada de `inicio <= agora < fim`.
  **Não** é serviço de alerta em tempo real garantido: é o canal oficial publicado pelo INMET.
- **Open-Meteo `current` (tempo presente):** `https://api.open-meteo.com/v1/forecast?latitude=..
  &longitude=..&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,
  weather_code&timezone=..` — HTTP 200; resposta traz `current.time` (hora local do fuso pedido,
  passo de 15 min), `temperature_2m`, `relative_humidity_2m`, `apparent_temperature`,
  `precipitation`, `weather_code` (código WMO). É **modelo numérico**, não estação e não
  reanálise ERA5 — por isso fica numa seção separada ("Brasil agora") e é rotulado como tal.
  O ponto retornado é o centroide do pixel do modelo (~0,25°), não a estação.

**IDAP (Defesa Civil):** não há endpoint público de dados abertos validado ao vivo em 2026-12-22
(os endereços testados não responderam ou não expõem registros). A seção "Registros públicos da
Defesa Civil (IDAP)" existe na página com o estado vazio explícito — nenhum registro é inventado —
e só será preenchida quando um canal público validado for verificado.

## Fontes condicionais (não integradas no MVP — só após viabilidade)

| Fonte | Uso pretendido | Motivo de não integrar agora | Critério de entrada |
|---|---|---|---|
| INMET (estações automáticas) | Observação de estação real | Acesso bruto instável (conexão resetada no teste de 2026-12-22); dado com falhas | Mecanismo de acesso vigente verificado + contrato de qualidade |
| NASA GPM IMERG | Chuva por satélite quase em tempo real | Cadastro/latência a verificar | Verificar cadastro, latência e versão |
| ERA5-Land / Copernicus | Reanálise de alta resolução | Exige conta/CDS API | Custo zero e termos verificados |
| CEMADEN | Alertas/pluviômetros | Termos a verificar | Fonte estável e termos |
| ANA / HidroWeb | Hidrologia | Termos/estabilidade a verificar | Fonte estável e termos |
| Avisos INMET (RSS) | Alertas oficiais vigentes | **Integrado** (página "Brasil agora") | — |
| IDAP / Defesa Civil (registros) | Registros de alertas por canal | Sem endpoint público validado ao vivo | Canal público estável + termos |
| Digital (páginas públicas) | Observabilidade digital | Laboratório separado | Termos verificados; sem inferência climática |

## Princípios

- Nenhum endpoint inventado: toda URL acima foi testada ao vivo e está em `data/bruto/`.
- Projeto experimental. **Não é alerta oficial.** Links: NOAA/CPC, CPTEC/INPE, INMET,
  CEMADEN, Defesa Civil, ONS.
- Os dados seguem a licença de cada fonte; o código próprio é MIT.
