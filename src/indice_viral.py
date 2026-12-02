"""
Índice de Potencial Viral (0–100) — indicador COMPARATIVO, não uma previsão.

Componentes (cada um vira um percentil 0–100 dentro do conjunto pesquisado):
  1. Desempenho de visualizações -> log(visualizações)                       peso 0,25
  2. Engajamento                 -> (curtidas + comentários)/views × 100      peso 0,25
  3. Velocidade                  -> visualizações por dia desde a publicação  peso 0,25
  4. Idade (recência)            -> exp(-idade/90): vídeos recentes pontuam mais peso 0,10
  5. Desempenho relativo         -> z-score de log(views) dentro do próprio tema,
                                    convertido em probabilidade pela normal (SciPy) peso 0,15

Se um componente não puder ser calculado para um vídeo (ex.: curtidas ocultas),
os pesos restantes são redistribuídos e a coluna 'componentes_usados' informa
quantos entraram no cálculo. Com menos de 3 componentes o vídeo fica como
"Indisponível" (não há dados suficientes para compará-lo de forma justa).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .config import FAIXAS_POTENCIAL

PESOS = {"visualizacoes": 0.25, "engajamento": 0.25, "velocidade": 0.25, "recencia": 0.10, "relativo": 0.15}


def _percentil(s: pd.Series) -> pd.Series:
    validos = s.dropna()
    if validos.nunique() <= 1:
        return pd.Series(np.where(s.notna(), 50.0, np.nan), index=s.index)
    return s.map(lambda v: stats.percentileofscore(validos, v, kind="mean") if pd.notna(v) else np.nan)


def classificar(valor: float) -> str:
    if pd.isna(valor):
        return "Indisponível"
    for ini, fim, nome in FAIXAS_POTENCIAL:
        if ini <= valor < fim:
            return nome
    return "Indisponível"


def calcular(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    log_views = np.log1p(df["visualizacoes"])

    def _z(g):
        if g.notna().sum() < 3 or g.std() == 0:
            return pd.Series(np.nan, index=g.index)
        return (g - g.mean()) / g.std()
    z_tema = log_views.groupby(df["tema"]).transform(_z)

    comp = pd.DataFrame({
        "visualizacoes": _percentil(log_views),
        "engajamento": _percentil(df["engajamento"]),
        "velocidade": _percentil(df["velocidade_views_dia"]),
        "recencia": np.exp(-df["idade_dias"] / 90) * 100,
        "relativo": pd.Series(stats.norm.cdf(z_tema), index=df.index).where(z_tema.notna()) * 100,
    })
    pesos = pd.Series(PESOS)
    disponivel = comp.notna()
    soma = disponivel.mul(pesos).sum(axis=1)
    indice = comp.fillna(0).mul(pesos).sum(axis=1) / soma.replace(0, np.nan)

    # Precisa de visualizações + pelo menos 2 outros componentes; com menos que isso o índice
    # dependeria só das views e inflaria vídeos sem dados (ex.: Shorts não abertos)
    valido = disponivel["visualizacoes"] & (disponivel.sum(axis=1) >= 3)
    df["indice_viral"] = indice.where(valido).round(1)
    df["potencial"] = df["indice_viral"].map(classificar)
    df["componentes_usados"] = disponivel.sum(axis=1)
    for c in comp:
        df[f"comp_{c}"] = comp[c].round(1)
    return df
