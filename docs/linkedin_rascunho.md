# Rascunho de post para o LinkedIn — NÃO PUBLICAR sem aprovação do Pedro

> Rascunho factual e pessoal. Não promete previsão, não exagera, não é alerta oficial.
> Revisar antes de qualquer publicação.

---

Trabalho com monitoramento em NOC e estudo Ciência de Dados na FIAP. Juntando as
duas coisas, construí um observatório público e gratuito do El Niño: o **Pulso El Niño**.

Ele acompanha o ENSO (RONI/ONI da NOAA), chuva e temperatura de 15 cidades-sentinela
brasileiras (Open-Meteo), energia por subsistema (EAR/ENA do ONS) e focos de calor
(INPE) — com **fonte, data, método e estado de saúde de cada coleta** visíveis na tela.

Alguns aprendizados concretos:
- Dado mensal não é "ao vivo": é preciso mostrar referência, emissão e idade do dado.
- O índice experimental só é calculado com cobertura suficiente; senão é "dados
  insuficientes" — nunca verde por acidente.
- Separar **incidente técnico** (falha de coleta) de **observação ambiental**
  (chuva extrema medida) muda a leitura do painel.
- Correlação não é causalidade — e resultado negativo também é resultado.

Tudo em Python + GitHub Actions + Streamlit, com custo zero de infraestrutura, código
aberto (MIT) e sem depender de chave de LLM.

⚠️ Projeto experimental de portfólio. Não é alerta oficial e não substitui os órgãos
competentes (NOAA/CPC, CPTEC/INPE, INMET, CEMADEN, Defesa Civil, ONS).

Links: [repositório no GitHub] · [dashboard público]

---

**Checklist antes de publicar:**
- [ ] Pedro revisou o texto e concorda
- [ ] Link público do dashboard testado (abre sem login)
- [ ] Prints reais anexados (não mockups)
- [ ] Achado concreto conferido nos dados
