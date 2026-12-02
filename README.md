# YouTube Viral Intelligence

Sistema de análise de tendências do YouTube com Python e Streamlit.

## Como rodar (VS Code)

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
playwright install chromium
streamlit run app.py
```

Teste rápido do robô, direto no terminal (sem o Streamlit):

```bash
python -m src.coleta_navegacao --tema "Inteligência Artificial" --visivel
```

## Estrutura

```
app.py                   Dashboard Streamlit (8 abas)
src/config.py            Constantes, colunas e limites da coleta
src/coleta_navegacao.py  Robô Playwright + BeautifulSoup (pesquisa pública do YouTube)
src/coleta_api.py        Alternativa oficial: YouTube Data API v3 (opcional)
src/tratamento.py        Pandas/NumPy: padronização, limpeza, ausentes, indicadores
src/estatistica.py       SciPy: média, mediana, desvio, correlação, outliers, testes
src/indice_viral.py      Índice de potencial viral 0–100 + classificação
src/graficos.py          Plotly: gráficos e mapas de calor
src/oportunidades.py     Padrões do top 25% e propostas de conteúdo original
src/relatorio.py         Respostas do desafio + relatório Markdown
src/banco.py             SQLite (dados/youtube_viral.db)
src/dados_sinteticos.py  Dados falsos só para testar
```

## Como o robô funciona

1. Abre `youtube.com/results?search_query=<tema>` (página pública, sem login, sem chave de API).
2. Lê os resultados do JSON da página (`ytInitialData`) e rola a página para carregar mais.
3. Abre cada vídeo para ler curtidas, comentários, data exata e categoria (`ytInitialPlayerResponse`).
4. Pausa de alguns segundos entre páginas e limite de vídeos por pesquisa.
5. Se aparecer CAPTCHA, consentimento, login ou verificação de idade, **para** — nada é contornado.
6. Consulta o `robots.txt` e registra no log o que ele diz para a página de pesquisa e para as de vídeo.

Dados que a página não mostra ficam **ausentes** (vazios), nunca estimados.
A data "há 3 semanas" vira uma data **aproximada** (coluna `data_aproximada = 1`); dia/horário de
publicação só entram no mapa de calor com data exata.

## Fórmulas
- **Engajamento** = (curtidas + comentários) / visualizações × 100
- **Índice viral (0–100)**: percentis de visualizações, engajamento e visualizações/dia, recência e
  desempenho relativo ao tema (z-score → normal). Baixo < 40 ≤ Moderado < 60 ≤ Alto < 80 ≤ Muito alto.
- **Curtos x longos**: Mann-Whitney (até 4 min x mais de 4 min) e Kruskal-Wallis entre faixas de duração.
