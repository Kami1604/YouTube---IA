"""Gráficos interativos e mapas de calor com Plotly."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .tratamento import DIAS_SEMANA

ORDEM_POTENCIAL = ["Baixo", "Moderado", "Alto", "Muito alto"]
ORDEM_DURACAO = ["Short (≤1 min)", "Curto (1–4 min)", "Médio (4–20 min)", "Longo (>20 min)", "Desconhecida"]
CORES_POTENCIAL = {"Baixo": "#9aa5b1", "Moderado": "#f2c14e", "Alto": "#f08a4b", "Muito alto": "#d7263d"}
TEMPLATE = "plotly_white"

NOMES = {
    "visualizacoes": "Visualizações", "curtidas": "Curtidas", "comentarios": "Comentários",
    "engajamento": "Engajamento (%)", "velocidade_views_dia": "Visualizações por dia",
    "indice_viral": "Índice viral", "duracao_min": "Duração (min)", "idade_dias": "Idade (dias)",
    "posicao_busca": "Posição na pesquisa", "tamanho_titulo": "Tamanho do título",
    "tema": "Tema", "faixa_duracao": "Duração", "tipo": "Tipo", "categoria": "Categoria",
}


def nome(c: str) -> str:
    return NOMES.get(c, c)


def ranking(df: pd.DataFrame, metrica: str, n: int = 15) -> go.Figure:
    top = df.dropna(subset=[metrica]).nlargest(n, metrica).copy()
    top["rotulo"] = top["titulo"].fillna("").astype(str).str[:55] + " · " + top["canal"].fillna("?").astype(str)
    fig = px.bar(top.iloc[::-1], x=metrica, y="rotulo", color="tema", orientation="h",
                 hover_data=["url", "faixa_duracao", "indice_viral"], template=TEMPLATE,
                 labels=NOMES | {"rotulo": ""}, title=f"Top {n} vídeos por {nome(metrica).lower()}")
    fig.update_layout(height=max(400, 30 * len(top)))
    return fig


def distribuicao(df: pd.DataFrame, metrica: str, log: bool = True) -> go.Figure:
    return px.histogram(df.dropna(subset=[metrica]), x=metrica, color="tema", marginal="box",
                        log_x=log, barmode="overlay", opacity=0.65, template=TEMPLATE, labels=NOMES,
                        title=f"Distribuição de {nome(metrica).lower()}" + (" (escala log)" if log else ""))


def boxplot_grupos(df: pd.DataFrame, grupo: str, metrica: str, log: bool = True) -> go.Figure:
    ordem = {"faixa_duracao": [o for o in ORDEM_DURACAO if o in set(df[grupo])]} if grupo == "faixa_duracao" else None
    fig = px.box(df.dropna(subset=[metrica]), x=grupo, y=metrica, color=grupo, points="all",
                 log_y=log, template=TEMPLATE, labels=NOMES, category_orders=ordem,
                 title=f"{nome(metrica)} por {nome(grupo).lower()}")
    fig.update_layout(showlegend=False)
    return fig


def dispersao(df: pd.DataFrame, x: str, y: str) -> go.Figure:
    d = df.dropna(subset=[x, y])
    return px.scatter(d, x=x, y=y, color="tema", size=d["indice_viral"].fillna(10).clip(lower=5),
                      hover_data=["titulo", "canal", "url"], log_x=x in ("visualizacoes", "curtidas", "comentarios",
                                                                       "velocidade_views_dia"),
                      log_y=y in ("visualizacoes", "curtidas", "comentarios", "velocidade_views_dia"),
                      template=TEMPLATE, labels=NOMES, title=f"{nome(y)} x {nome(x)}")


def heatmap_correlacao(r: pd.DataFrame, p: pd.DataFrame) -> go.Figure:
    texto = r.round(2).astype(str) + np.where(p < 0.05, "*", "")
    fig = go.Figure(go.Heatmap(z=r.values, x=r.columns, y=r.index, zmin=-1, zmax=1,
                               colorscale="RdBu", reversescale=True, text=texto.values,
                               texttemplate="%{text}", hovertemplate="%{y} x %{x}: %{z:.2f}<extra></extra>"))
    fig.update_layout(title="Correlação de Spearman (* = p < 0,05)", template=TEMPLATE, height=600)
    return fig


def heatmap(tabela: pd.DataFrame, titulo: str, formato: str = ".1f", escala: str = "YlOrRd") -> go.Figure:
    fig = go.Figure(go.Heatmap(z=tabela.values, x=[str(c) for c in tabela.columns],
                               y=[str(i) for i in tabela.index], colorscale=escala,
                               texttemplate="%{z:" + formato + "}", hoverongaps=False))
    fig.update_layout(title=titulo, template=TEMPLATE, height=max(350, 45 * len(tabela) + 150))
    return fig


def tabela_tema_metricas(df: pd.DataFrame, metricas: list[str]) -> pd.DataFrame:
    """Mediana de cada métrica por tema, normalizada 0–100 entre os temas."""
    med = df.groupby("tema")[metricas].median().dropna(axis=1, how="all")
    amp = (med.max() - med.min()).replace(0, np.nan)
    return ((med - med.min()) / amp * 100).round(0).rename(columns=NOMES)


def tabela_tema_potencial(df: pd.DataFrame) -> pd.DataFrame:
    t = pd.crosstab(df["tema"], df["potencial"], normalize="index") * 100
    return t.reindex(columns=[c for c in ORDEM_POTENCIAL if c in t.columns])


def tabela_tema_categoria(df: pd.DataFrame) -> pd.DataFrame:
    return df.pivot_table(index="categoria", columns="tema", values="indice_viral", aggfunc="median")


def tabela_tema_duracao(df: pd.DataFrame) -> pd.DataFrame:
    t = df.pivot_table(index="tema", columns="faixa_duracao", values="visualizacoes", aggfunc="median")
    return t.reindex(columns=[c for c in ORDEM_DURACAO if c in t.columns])


def tabela_dia_hora(df: pd.DataFrame, valor: str = "indice_viral") -> pd.DataFrame:
    d = df.dropna(subset=["dia_semana", "hora"]).copy()
    d["faixa_hora"] = pd.cut(d["hora"], [-1, 5, 11, 17, 23], labels=["0–5h", "6–11h", "12–17h", "18–23h"])
    t = d.pivot_table(index="dia_semana", columns="faixa_hora", values=valor, aggfunc="median", observed=False)
    return t.reindex([x for x in DIAS_SEMANA if x in t.index])


def contagem_dia_hora(df: pd.DataFrame) -> pd.DataFrame:
    d = df.dropna(subset=["dia_semana", "hora"])
    t = pd.crosstab(d["dia_semana"], d["hora"].astype(int))
    return t.reindex([x for x in DIAS_SEMANA if x in t.index])


def barras_potencial(df: pd.DataFrame) -> go.Figure:
    cont = df["potencial"].value_counts().reindex(ORDEM_POTENCIAL + ["Indisponível"]).dropna()
    fig = px.bar(x=cont.index, y=cont.values, color=cont.index, template=TEMPLATE,
                 color_discrete_map={**CORES_POTENCIAL, "Indisponível": "#e0e0e0"},
                 title="Vídeos por faixa de potencial viral", labels={"x": "", "y": "Vídeos"})
    fig.update_layout(showlegend=False)
    return fig


def barras_frequencia(contagem: pd.Series, titulo: str) -> go.Figure:
    return px.bar(x=contagem.values[::-1], y=contagem.index[::-1], orientation="h",
                  template=TEMPLATE, title=titulo, labels={"x": "Frequência", "y": ""})


# ------------------------------------------------------------------ pizzas
def pizza(valores: pd.Series, titulo: str, cores: dict | None = None, max_fatias: int = 7) -> go.Figure:
    """Gráfico de rosca. Agrupa fatias pequenas em 'Outros' para manter a leitura fácil."""
    v = valores.dropna()
    v = v[v > 0].sort_values(ascending=False)
    if len(v) > max_fatias:
        v = pd.concat([v.iloc[:max_fatias - 1], pd.Series({"Outros": v.iloc[max_fatias - 1:].sum()})])
    fig = px.pie(names=v.index.astype(str), values=v.values, hole=0.45, title=titulo, template=TEMPLATE,
                 color=v.index.astype(str), color_discrete_map=cores or {})
    fig.update_traces(textinfo="percent+label", textposition="inside", insidetextorientation="horizontal",
                      hovertemplate="%{label}<br>%{value:,.0f} (%{percent})<extra></extra>", sort=False)
    fig.update_layout(legend=dict(orientation="h", y=-0.1), margin=dict(t=60, b=20, l=10, r=10), height=420)
    return fig


def pizza_potencial(df: pd.DataFrame) -> go.Figure:
    cont = df["potencial"].value_counts().reindex(ORDEM_POTENCIAL + ["Indisponível"]).dropna()
    return pizza(cont, "Vídeos por faixa de potencial viral",
                 {**CORES_POTENCIAL, "Indisponível": "#d0d0d0"})


def pizza_views_tema(df: pd.DataFrame) -> go.Figure:
    return pizza(df.groupby("tema")["visualizacoes"].sum(), "Participação de cada tema no total de visualizações")


def pizza_formato(df: pd.DataFrame, titulo: str = "Vídeos por duração") -> go.Figure:
    cont = df["faixa_duracao"].value_counts().reindex(ORDEM_DURACAO).dropna()
    return pizza(cont, titulo)


def pizza_categoria(df: pd.DataFrame) -> go.Figure:
    return pizza(df["categoria"].value_counts(), "Vídeos por categoria de conteúdo")


def pizza_views_formato(df: pd.DataFrame) -> go.Figure:
    soma = df.groupby("faixa_duracao")["visualizacoes"].sum().reindex(ORDEM_DURACAO).dropna()
    return pizza(soma, "Participação de cada duração no total de visualizações")
