"""Respostas automáticas ao desafio e relatório estatístico em Markdown."""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from . import estatistica as est
from . import oportunidades as op


def _fmt(v, casas=1):
    if v is None or pd.isna(v):
        return "n/d"
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def respostas_desafio(df: pd.DataFrame) -> dict[str, str]:
    r = {}
    por_tema = df.groupby("tema")["visualizacoes"].agg(["median", "max", "sum"]).sort_values("median", ascending=False)
    lider = por_tema.index[0]
    maior = df.loc[df["visualizacoes"].idxmax()]
    r["1. Qual assunto apresentou os vídeos com maior número de visualizações?"] = (
        f"**{lider}** teve a maior mediana: {_fmt(por_tema.loc[lider, 'median'], 0)} visualizações por vídeo. "
        f"O vídeo mais visto da amostra é de **{maior['tema']}** ({_fmt(maior['visualizacoes'], 0)} views: "
        f"\"{maior['titulo']}\"). Ranking por mediana: "
        + " > ".join(f"{t} ({_fmt(v, 0)})" for t, v in por_tema["median"].items()) + ".")

    cmp = op.comparar_caracteristicas(df)
    if not cmp.empty:
        rel = ((cmp["Top 25%"] - cmp["Demais 75%"]).abs() / cmp.abs().max(axis=1).replace(0, 1))
        itens = [f"{i}: {_fmt(cmp.loc[i, 'Top 25%'])} no top 25% x {_fmt(cmp.loc[i, 'Demais 75%'])} nos demais"
                 for i in rel.sort_values(ascending=False).index[:5]]
        r["2. Quais características aparecem nos conteúdos de melhor desempenho?"] = "; ".join(itens) + "."

    curtos = df["faixa_duracao"].isin(["Short (≤1 min)", "Curto (1–4 min)"])
    longos = df["faixa_duracao"].isin(["Médio (4–20 min)", "Longo (>20 min)"])
    d = df.assign(grupo_duracao=np.select([curtos, longos], ["curto", "longo"], default="desconhecido"))
    res = est.comparar_dois_grupos(d, "grupo_duracao", "curto", "longo", "visualizacoes")
    res_eng = est.comparar_dois_grupos(d, "grupo_duracao", "curto", "longo", "engajamento")
    if res.get("ok"):
        txt = (f"Curtos (até 4 min, incluindo Shorts; n={res['n_a']}) x longos (mais de 4 min; n={res['n_b']}). "
               f"Visualizações medianas: {_fmt(res['mediana_a'], 0)} x {_fmt(res['mediana_b'], 0)}; "
               f"Mann-Whitney p = {res['p']:.4f} → "
               + ("diferença significativa." if res["significativo"] else "sem diferença significativa."))
        if res_eng.get("ok"):
            txt += (f" Engajamento mediano: {_fmt(res_eng['mediana_a'], 2)}% x {_fmt(res_eng['mediana_b'], 2)}% "
                    f"(p = {res_eng['p']:.4f}).")
        r["3. Existem diferenças entre vídeos curtos e longos?"] = txt
    else:
        r["3. Existem diferenças entre vídeos curtos e longos?"] = f"Dados insuficientes ({res.get('motivo')})."

    vel = df.groupby("tema")["velocidade_views_dia"].median().sort_values(ascending=False)
    eng = df.groupby("tema")["engajamento"].median()
    kw = est.comparar_varios_grupos(df, "tema", "velocidade_views_dia")
    txt = ("Visualizações por dia (mediana) — indica interesse atual: "
           + ", ".join(f"{t} {_fmt(v, 0)}/dia (engajamento {_fmt(eng.get(t), 2)}{'%' if pd.notna(eng.get(t)) else ''})" for t, v in vel.items()) + ". ")
    if kw.get("ok"):
        txt += (f"Kruskal-Wallis: H = {kw['H']:.2f}, p = {kw['p']:.4f} — "
                + ("os temas diferem significativamente." if kw["significativo"]
                   else "sem diferença significativa entre os temas."))
    r["4. Quais temas parecem apresentar maior interesse?"] = txt

    r["5. Quais oportunidades de criação de conteúdo foram identificadas?"] = " ".join(
        f"({i + 1}) {s}" for i, s in enumerate(op.sugestoes(df))) or "Dados insuficientes."
    r["6. Como desenvolver um conteúdo original inspirado nos padrões encontrados?"] = (
        "Usar os padrões (duração, estilo de título, categoria, frequência) como ponto de partida, mas com "
        "assunto, roteiro, imagens e opinião próprios — sem copiar vídeos de terceiros. Publicar, medir com "
        "o mesmo índice e comparar. As associações observadas não provam causa e efeito.")
    return r


def gerar_markdown(df: pd.DataFrame, rel_limpeza: dict) -> str:
    linhas = [
        "# YouTube Viral Intelligence — Relatório de análise estatística",
        f"Gerado em {datetime.now():%d/%m/%Y %H:%M}. Vídeos analisados: {len(df)}. "
        f"Temas: {', '.join(sorted(df['tema'].unique()))}. Fontes: {', '.join(sorted(df['fonte'].unique()))}.",
        "", "## 1. Tratamento dos dados",
        f"- Linhas recebidas: {rel_limpeza.get('linhas_recebidas')}",
        f"- Duplicados removidos: {rel_limpeza.get('duplicados_removidos')}",
        f"- Valores inconsistentes anulados: {rel_limpeza.get('valores_inconsistentes_anulados')}",
        f"- Linhas sem visualizações removidas: {rel_limpeza.get('linhas_sem_visualizacoes_removidas')}",
        f"- Datas aproximadas (a partir de \"há X dias\"): {int(df['data_aproximada'].sum())}",
        "- Dados ausentes NÃO foram estimados; aparecem como 'n/d'.",
        "", "## 2. Estatística descritiva", est.tabela_resumo(df).round(2).to_markdown(), "",
        "## 3. Normalidade",
    ]
    nt = est.teste_normalidade(df["visualizacoes"])
    linhas.append(f"{nt.get('teste')} nas visualizações: p = {_fmt(nt.get('p'), 4)}; em log: p = {_fmt(nt.get('p_log'), 4)}. "
                  "Por isso foram usados testes não paramétricos (Spearman, Mann-Whitney, Kruskal-Wallis).")
    r, _ = est.correlacoes(df)
    linhas += ["", "## 4. Correlações (Spearman)", r.round(2).to_markdown(), "", "## 5. Valores atípicos"]
    out = est.outliers(df, "visualizacoes")
    linhas.append(f"{len(out)} vídeos atípicos em visualizações (critério IQR ou z-robusto > 3,5).")
    if not out.empty:
        linhas.append(out[["tema", "titulo", "visualizacoes", "url"]].head(10).to_markdown(index=False))
    linhas += ["", "## 6. Respostas ao desafio de interpretação"]
    for perg, resp in respostas_desafio(df).items():
        linhas += [f"**{perg}**", "", resp, ""]
    linhas += ["## 7. Limitações",
               "- A amostra é o que a pesquisa do YouTube devolveu (ordem de relevância), não uma amostra aleatória.",
               "- Curtidas/comentários podem estar ocultos ou não carregados; ficam ausentes.",
               "- Datas \"há X semanas\" são aproximadas; dia/horário só são analisados com data exata.",
               "- Correlações e mapas de calor mostram associações, não causalidade."]
    return "\n".join(linhas)
