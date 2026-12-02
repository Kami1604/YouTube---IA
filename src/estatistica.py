"""Análise estatística com SciPy."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

METRICAS = {
    "visualizacoes": "Visualizações",
    "curtidas": "Curtidas",
    "comentarios": "Comentários",
    "engajamento": "Engajamento (%)",
    "velocidade_views_dia": "Visualizações/dia",
    "duracao_min": "Duração (min)",
    "idade_dias": "Idade (dias)",
    "posicao_busca": "Posição na pesquisa",
    "tamanho_titulo": "Tamanho do título",
    "indice_viral": "Índice viral",
}


def metrica_principal(df: pd.DataFrame) -> str:
    return "visualizacoes"


def resumo(serie: pd.Series) -> dict:
    x = serie.dropna().to_numpy(dtype=float)
    if len(x) == 0:
        return {"n": 0}
    d = stats.describe(x)
    return {
        "n": int(d.nobs),
        "média": float(d.mean),
        "mediana": float(np.median(x)),
        "desvio_padrão": float(np.sqrt(d.variance)) if d.nobs > 1 else np.nan,
        "mínimo": float(d.minmax[0]),
        "máximo": float(d.minmax[1]),
        "assimetria": float(d.skewness) if d.nobs > 2 else np.nan,
        "curtose": float(d.kurtosis) if d.nobs > 3 else np.nan,
        "IQR": float(stats.iqr(x)),
        "coef_variação_%": float(stats.variation(x) * 100) if d.mean else np.nan,
    }


def tabela_resumo(df: pd.DataFrame) -> pd.DataFrame:
    linhas = {METRICAS[c]: resumo(df[c]) for c in METRICAS if c in df}
    return pd.DataFrame(linhas).T


def correlacoes(df: pd.DataFrame, metodo: str = "spearman") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Matriz de correlação + matriz de p-valores (pares com dados disponíveis)."""
    cols = [c for c in METRICAS if c in df and df[c].notna().sum() >= 5 and df[c].nunique() > 1]
    r = pd.DataFrame(np.nan, index=cols, columns=cols)
    p = r.copy()
    func = stats.spearmanr if metodo == "spearman" else stats.pearsonr
    for a in cols:
        for b in cols:
            if a == b:
                r.loc[a, b], p.loc[a, b] = 1.0, 0.0
                continue
            par = df[[a, b]].dropna()
            if len(par) >= 5 and par[a].nunique() > 1 and par[b].nunique() > 1:
                res = func(par[a], par[b])
                r.loc[a, b], p.loc[a, b] = res[0], res[1]
    nomes = {c: METRICAS[c] for c in cols}
    return r.rename(index=nomes, columns=nomes), p.rename(index=nomes, columns=nomes)


def outliers(df: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Valores atípicos por dois critérios: IQR (Tukey) e z-score robusto (MAD)."""
    x = df[coluna]
    validos = x.dropna()
    if len(validos) < 5:
        return df.iloc[0:0].assign(z_robusto=pd.Series(dtype=float), limite_iqr=pd.Series(dtype=float))
    q1, q3 = np.percentile(validos, [25, 75])
    lim_sup = q3 + 1.5 * (q3 - q1)
    mad = stats.median_abs_deviation(validos, scale="normal")
    z_rob = (x - validos.median()) / mad if mad else pd.Series(0, index=x.index)
    out = df.assign(z_robusto=z_rob, limite_iqr=lim_sup)
    return out[(x > lim_sup) | (z_rob.abs() > 3.5)].sort_values(coluna, ascending=False)


def teste_normalidade(serie: pd.Series) -> dict:
    x = serie.dropna()
    if len(x) < 8:
        return {"teste": "amostra pequena", "p": np.nan}
    xlog = np.log1p(x)
    if len(x) <= 5000:
        _, p = stats.shapiro(x)
        _, plog = stats.shapiro(xlog)
        nome = "Shapiro-Wilk"
    else:
        _, p = stats.normaltest(x)
        _, plog = stats.normaltest(xlog)
        nome = "D'Agostino-Pearson"
    return {"teste": nome, "p": float(p), "p_log": float(plog),
            "normal": bool(p > 0.05), "log_normal": bool(plog > 0.05)}


def comparar_dois_grupos(df: pd.DataFrame, coluna_grupo: str, a: str, b: str, metrica: str) -> dict:
    """Mann-Whitney U (não paramétrico) — ex.: vídeos curtos x longos, Reels x Imagem."""
    xa = df.loc[df[coluna_grupo] == a, metrica].dropna()
    xb = df.loc[df[coluna_grupo] == b, metrica].dropna()
    if len(xa) < 3 or len(xb) < 3:
        return {"ok": False, "motivo": "menos de 3 observações em um dos grupos"}
    u, p = stats.mannwhitneyu(xa, xb, alternative="two-sided")
    efeito = 1 - 2 * u / (len(xa) * len(xb))  # correlação rank-bisserial
    return {"ok": True, "n_a": len(xa), "n_b": len(xb), "mediana_a": float(xa.median()),
            "mediana_b": float(xb.median()), "U": float(u), "p": float(p),
            "efeito_rank_bisserial": float(-efeito), "significativo": bool(p < 0.05)}


def comparar_varios_grupos(df: pd.DataFrame, coluna_grupo: str, metrica: str) -> dict:
    """Kruskal-Wallis — ex.: os temas diferem em desempenho?"""
    grupos = [g[metrica].dropna() for _, g in df.groupby(coluna_grupo, observed=True)]
    grupos = [g for g in grupos if len(g) >= 3]
    if len(grupos) < 2:
        return {"ok": False, "motivo": "precisa de 2+ grupos com 3+ observações"}
    h, p = stats.kruskal(*grupos)
    return {"ok": True, "H": float(h), "p": float(p), "grupos": len(grupos), "significativo": bool(p < 0.05)}
