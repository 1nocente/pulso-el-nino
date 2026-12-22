# Metodologia — Pulso El Niño

Documento da metodologia científica. Cada indicador tem método, unidade,
período de referência e limitações declarados. **Associação não é causalidade.**
**Não é alerta oficial.**

## 1. Classificação ENSO (NOAA/CPC)

- **RONI** é o índice oficial atual da NOAA (anomalia relativa de SST no Niño 3.4).
- **ONI** é complementar histórico (anomalia com base de 30 anos).
- **Regra de episódio:** ±0,5 °C por **5 sobreposições consecutivas** (regra oficial
  da NOAA/CPC). RONI aplica limiar relativo; a mesma regra de 5 sobreposições é usada.
- Episódios: El Niño (≥ +0,5 °C), La Niña (≤ −0,5 °C), neutro (entre).
- Índice mensal **não é métrica ao vivo**. A data de publicação e de consulta fica
  visível. Valores recentes são revisáveis: revisões preservadas no bruto (hash + manifesto).

## 2. Climatologia e anomalias

- Período de referência principal: **1991–2020** quando houver série suficiente.
  No MVP, a janela do Open-Meteo é curta (~40 dias) → a climatologia é a média
  **por mês do ano dentro da janela**, e isso é declarado como limitado na tela.
- Sazonalidade sempre considerada: janeiro não se compara com média anual.
- Anomalia = valor − climatologia do mês do ano.
- **Z robusto** = (x − mediana) / (1,4826 × MAD). MAD zero ou amostra insuficiente
  → **não calculado** (NaN), documentado.
- Chuva: acumulados de 7 e 30 dias; percentis históricos locais (95/99).
- **Ausente nunca vira zero.** Dia climático no fuso local da cidade.

## 3. SPI (seca meteorológica) — implementado com CHIRPS v3.0

- SPI-3/6/12 com chuva mensal acumulada, ajuste **Gamma** de dois parâmetros,
  transformação para Normal(0,1), correção de Thom para probabilidade de zero.
- Implementação didática em `src/pulso/analise.py::spi`; validar contra o produto
  do Climate Hazards Center antes de publicar.
- **Pré-requisito:** série longa validada (CHIRPS ou arquivo equivalente). Sem série
  longa, retorna NaN — nunca inventa SPI com série curta.
- **Série usada:** CHIRPS v3.0 mensal (1997-01 → 2026-11, 359 meses, 15 cidades), agregada
  por cidade (pixel + vizinhança 3×3, mediana). Climatologia 1991–2020 por mês do ano.
- **Ajuste por mês final (corrigido):** Gamma de 2 parâmetros ajustada **separadamente
  para cada mês calendário do acumulado** (jan, fev, …), com amostra mínima de **20 anos
  por mês** e correção de Thom para zeros; meses com amostra insuficiente ficam NaN.
  Antes o ajuste era único para toda a série (misturava sazonalidade).
- **Climatologia por escala (corrigido):** a anomalia de 3, 6 e 12 meses é comparada com
  a climatologia do **acumulado da mesma janela** naquele mês final (`climatologia_3m`,
  `climatologia_6m`, `climatologia_12m`, calculadas sobre 1991–2020). Não se multiplica
  a climatologia mensal para uma janela de 90 ou 180 dias — cada janela tem a sua base
  temporal correspondente, e janelas sem histórico suficiente ficam vazias.
- **Detecção de seca:** episódios usam histerese com direção de déficit (`menor_que=True`):
  abre com SPI-3 **≤ −1,0** e fecha com SPI-3 **> −0,5**. Valor positivo nunca abre
  episódio de seca (corrige a histerese espúria anterior).
- **Status:** **SPI Experimental (índice experimental de seca)** — ainda **não validado** contra o
  produto do Climate Hazards Center; não é chamado de SPI oficial.

## 4. Correlação com defasagem (ENSO × Brasil)

- Pearson entre índice ENSO (mês t) e anomalia climática em t+lag, lag 0–6 meses,
  **removendo a média mensal** (controle de sazonalidade).
- Reporta r, n e p-valor; exige **n ≥ 24** para marcar `n_suficiente`.
- Limitações: amostra pequena e autocorrelação inflam dependência temporal;
  múltiplos testes não corrigidos → **exploração**, nunca prova causal.
- Implementado com a série longa CHIRPS (30 anos): `correlacao_defasagem_longa`
  (n ≥ 24 satisfeito; ex.: Belém r ≈ −0,3 em lag 0–3). Só usa **meses consecutivos**:
  uma lacuna não é transformada em defasagem errada. Ainda é **exploração**: sem
  correção para múltiplos testes e com autocorrelação — não é prova causal.

## 5. Índice experimental por setor (0–100)

**Não é probabilidade de enchente, incêndio ou apagão.** Indicador heurístico
descritivo de "quão adversas" estão as condições observadas. Faixas de cor são
heurísticas, não oficiais. Versão atual: `indice-v1`.

### Especificação (escrita antes do código)

| Setor | Componente | Peso | Essencial | Direção adversa | Normalização 0–100 | Cobertura mínima | Justificativa |
|---|---|---|---|---|---|---|---|
| `chuva_intensa` | `chuva_diaria_p99` | 0,60 | sim | alta | chuva do dia em [0, p99] da janela | 0,80 | Chuva diária rara é o sinal direto de evento extremo |
| `chuva_intensa` | `chuva_7d_percentil` | 0,40 | não | alta | acumulado 7d em [min, max] da janela | 0,80 | Persistência de chuva agrava o risco |
| `seca_calor_fogo` | `chuva_30d_percentil` | 0,40 | sim | baixa (percentil invertido) | percentil 0–100 invertido | 0,80 | Déficit hídrico de 30 dias é o sinal central de seca |
| `seca_calor_fogo` | `dias_quentes_p95` | 0,30 | não | alta | nº de dias > p95 local em [0, nº dias] | 0,80 | Calor extremo agrava seca e fogo |
| `seca_calor_fogo` | `focos_fogo_relativos` | 0,30 | não | alta | focos do estado vs. histórico | 0,80 | Fogo é por estado, não por cidade (ausente no escopo cidade) |
| `hidroenergia` | `ear_percentual_baixo` | 0,50 | sim | baixa | EAR % em [0, 100] | 0,80 | Reservatório baixo é condição hidroenergética adversa |
| `hidroenergia` | `ena_pct_mlt_baixo` | 0,50 | não | baixa | ENA % MLT em [0, 200] | 0,80 | Afluência baixa em relação à média de longo termo |

### Fórmula

- Score = média ponderada dos componentes válidos, **renormalizada** pelo peso
  efetivamente usado.
- Calculado **somente** se cobertura ≥ 80% **e** os componentes essenciais presentes.
  Abaixo disso → `DADOS_INSUFICIENTES` (nunca verde).
- Componentes ausentes, cobertura e motivos são sempre exibidos.
- Faixas heurísticas: 0–25 `BAIXO`, 25–50 `MODERADO`, 50–75 `ELEVADO`, 75–100 `MUITO_ELEVADO`.
- Mudanças de peso/fórmula → nova versão (`indice-v2`), nunca silenciosa.
- Pesos iniciais são heurísticos explícitos; evitar dupla contagem; não ajustar
  parâmetro para "dar bonito".

## 6. Machine Learning — princípios de avaliação

- **Baseline primeiro** (climatologia e persistência). Modelo só vira produto se
  **vencer o baseline** em backtest **rolling-origin cronológico**.
- Divisão cronológica treino/validação/teste; sem vazamento de futuro; variável
  só entra se disponível no momento da previsão.
- Regressão: MAE, RMSE, R² quando fizer sentido. Classificação: precisão, recall,
  F1, PR-AUC, matriz de confusão, calibração. Sem meta arbitrária de acurácia.
- **Resultado negativo é resultado** e é publicado como experimento.
- **Backtest corrigido (2026-12-22):** ElasticNet vs. baseline climatologia expansiva
  (média do alvo só até a data de corte de cada fold),
  anomalia de chuva mensal (CHIRPS) em 15 cidades, teste nos últimos 25% (~88 meses),
  rolling-origin com re-treino anual. Correções desta rodada: (a) o RONI usado na origem
  t é o **último já publicado** até o fim do mês t (publicação esperada = fim do trimestre
  + 15 d → defasagem efetiva de ~2 meses sobre o rótulo), aplicado a treino e teste;
  (b) features padronizadas com `StandardScaler` ajustado **só no treino** de cada origem;
  (c) baseline = climatologia expansiva do treino (média do alvo só com dados até a
  origem de cada fold, sem olhar o futuro). Resultado: MAE médio baseline 51,45 mm →
  modelo 51,18 mm (**ganho de 0,5%**); 8/15 cidades venceram, 7 perderam;
  R² ≈ 0 (negativo em 9 cidades). **Conclusão: experimento com ganho marginal —
  NÃO promovido a produto.**
  Resultado negativo/marginal é publicado como resultado. Nada é "previsão oficial".

## 7. Tempo presente e avisos oficiais (página "Brasil agora")

- **Tempo presente:** bloco `current` da Forecast API do Open-Meteo
  (`temperature_2m`, `relative_humidity_2m`, `apparent_temperature`, `precipitation`,
  `weather_code`), 1 chamada por cidade-sentinela. É **modelo numérico**, não estação
  nem reanálise; o ponto é o centroide do pixel do modelo (~0,25°). São 15 marcadores
  pontuais: **não há interpolação** do território a partir deles.
- **Avisos INMET:** feed RSS oficial (`apiprevmet3.inmet.gov.br/avisos/rss`). O texto,
  a severidade (Perigo Potencial / Perigo / Grande Perigo), as áreas e o link são
  reproduzidos **como a fonte publica** — o projeto não cria, não edita e não
  reclassifica alertas. Vigência derivada do intervalo do próprio aviso
  (`inicio_utc <= agora < fim_utc`, fim exclusivo); datas do feed em UTC, exibidas em BRT.
- **Frescor:** `AO VIVO` se a coleta tem < 15 min (clima) ou < 5 min (INMET);
  senão `DESATUALIZADO`, mostrando há quanto tempo foi coletado. Cada card traz
  emitido pela fonte / válido até / coletado pelo sistema.
- **Ausência de aviso não é risco zero:** "Sem avisos vigentes na fonte oficial" diz
  apenas que o feed não tinha aviso vigente no instante da coleta.
- **IDAP:** registros públicos da Defesa Civil seriam exibidos com o canal informado
  pela fonte (Cell Broadcast, SMS...), sempre rotulados como cadastro oficial — **não**
  é interceptação de sinal de celular. Sem endpoint público validado, a seção fica
  vazia e diz isso; nenhum registro é inventado.

## 8. Limites gerais

- Projeto experimental de portfólio. **Não é alerta oficial** e não substitui
  NOAA/CPC, CPTEC/INPE, INMET, CEMADEN, Defesa Civil, ONS.
- EAR/ENA não medem apagão. Foco de calor não é incêndio confirmado nem área queimada.
- Cidades-sentinela (15, 3 por região) não representam a região inteira.
- Open-Meteo é reanálise/modelo, não estação oficial.
- Correlação não demonstra causalidade; evento isolado não é "causado pelo El Niño".
