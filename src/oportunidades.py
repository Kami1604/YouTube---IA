"""Identificação de padrões e oportunidades de conteúdo original."""
from __future__ import annotations

import re
from collections import Counter

import pandas as pd

STOPWORDS = set("""
a o e é de da do das dos em no na nos nas um uma uns umas para pra por com sem que se
seu sua seus suas meu minha eu você vocês ele ela eles elas isso isto esse essa este esta
mais muito muita já não sim mas ou como quando onde qual quais tem ter foi ser são está
the and for you your with this that are from have was all our out get its to of in on is
aqui ali lá até sobre entre todo toda todos todas hoje vai vem shorts short video vídeo
""".split())


def top_quartil(df: pd.DataFrame, coluna: str = "indice_viral") -> tuple[pd.DataFrame, pd.DataFrame]:
    corte = df[coluna].quantile(0.75)
    return df[df[coluna] >= corte], df[df[coluna] < corte]


def palavras(textos: pd.Series, n: int = 20, excluir: set[str] | None = None) -> pd.Series:
    excluir = excluir or set()
    cont = Counter()
    for t in textos.dropna():
        t = re.sub(r"#\w+|@\w+|https?://\S+", " ", str(t).lower())
        cont.update(p for p in re.findall(r"[a-zà-ú]{3,}", t) if p not in STOPWORDS and p not in excluir)
    return pd.Series(dict(cont.most_common(n)), dtype=float)


def palavras_sem_tema(df: pd.DataFrame, n: int = 15) -> pd.Series:
    temas = {p for t in df["tema"].dropna() for p in str(t).lower().split()}
    return palavras(df["titulo"], n, temas)


def hashtags(textos: pd.Series, n: int = 20) -> pd.Series:
    cont = Counter()
    for t in textos.dropna():
        cont.update(h.lower() for h in re.findall(r"#\w+", str(t)))
    return pd.Series(dict(cont.most_common(n)), dtype=float)


def comparar_caracteristicas(df: pd.DataFrame) -> pd.DataFrame:
    """Compara o quartil superior (índice viral) com os demais vídeos."""
    top, resto = top_quartil(df)
    if top.empty or resto.empty:
        return pd.DataFrame()

    def perfil(g):
        return pd.Series({
            "% Shorts": (g["faixa_duracao"] == "Short (≤1 min)").mean() * 100,
            "% vídeos longos (>20 min)": (g["faixa_duracao"] == "Longo (>20 min)").mean() * 100,
            "Duração mediana (min)": g["duracao_min"].median(),
            "Tamanho do título (mediana)": g["tamanho_titulo"].median(),
            "% título com número": g["titulo_tem_numero"].mean() * 100,
            "% título com pergunta": g["titulo_tem_pergunta"].mean() * 100,
            "% título com palavra em CAIXA ALTA": g["titulo_caixa_alta"].mean() * 100,
            "% título com emoji": g["titulo_tem_emoji"].mean() * 100,
            "Engajamento mediano (%)": g["engajamento"].median(),
            "Idade mediana (dias)": g["idade_dias"].median(),
            "Posição mediana na pesquisa": g["posicao_busca"].median(),
        })
    return pd.DataFrame({"Top 25%": perfil(top), "Demais 75%": perfil(resto)}).round(1)


def sugestoes(df: pd.DataFrame) -> list[str]:
    """Propostas de conteúdo ORIGINAL baseadas nos padrões (não copia vídeos)."""
    top, _ = top_quartil(df)
    if top.empty:
        return []
    ideias = []
    for tema, g in top.groupby("tema"):
        cat = g["categoria"].mode().iat[0] if g["categoria"].notna().any() else "Tutorial"
        dur = g["faixa_duracao"].mode().iat[0] if g["faixa_duracao"].notna().any() else "Médio"
        termos = ", ".join(palavras(g["titulo"], 3, set(str(tema).lower().split())).index)
        ideias.append(
            f"**{tema}** — vídeo **{dur.lower()}** na linha *{cat}*"
            + (f", explorando os assuntos recorrentes ({termos})" if termos else "")
            + ", com roteiro e ponto de vista próprios, título objetivo e uma pergunta ao público no final.")
    cmp = comparar_caracteristicas(df)
    if not cmp.empty:
        t = cmp.loc["Tamanho do título (mediana)", "Top 25%"]
        num = cmp.loc["% título com número", "Top 25%"]
        ideias.append(f"Títulos com cerca de {t:.0f} caracteres; {num:.0f}% dos vídeos de melhor "
                      "desempenho usam números no título (listas, anos, quantidades).")
    return ideias
