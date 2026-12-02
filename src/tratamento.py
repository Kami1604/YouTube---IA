"""Organização e tratamento dos dados com Pandas e NumPy."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .config import COLUNAS, COLUNAS_NUMERICAS

DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

# Usada quando a categoria oficial do YouTube não está disponível (heurística pelo título)
CATEGORIAS = {
    "Tutorial / Como fazer": ["como", "tutorial", "how to", "passo a passo", "aprenda", "guia", "curso", "aula"],
    "Lista / Top": ["top", "melhores", "piores", "coisas", "erros", "motivos", "dicas"],
    "Review / Análise": ["review", "análise", "analise", "vale a pena", "testei", "teste", "comparativo", " vs "],
    "Notícia / Novidade": ["novo", "nova", "lançamento", "lançou", "anuncia", "notícia", "news", "2026"],
    "Humor / Entretenimento": ["kkk", "engraçad", "react", "reagindo", "desafio", "challenge", "prank"],
    "Vlog / Rotina": ["vlog", "rotina", "um dia", "meu dia", "bastidores"],
    "Explicação / Documentário": ["entenda", "explicad", "por que", "porque", "história", "documentário", "o que é"],
}

UNIDADES_TEMPO = {"second": 1 / 86400, "minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7,
                  "month": 30.44, "year": 365.25,
                  "segundo": 1 / 86400, "minuto": 1 / 1440, "hora": 1 / 24, "dia": 1, "semana": 7,
                  "mês": 30.44, "mes": 30.44, "meses": 30.44, "ano": 365.25}


def converter_numero(texto) -> float | None:
    """'1.2M', '12K', '1,234,567', '3,4 mil', '2 mi' -> número. Inválido -> None."""
    if texto is None or (isinstance(texto, float) and np.isnan(texto)):
        return None
    if isinstance(texto, (int, float, np.number)):
        return float(texto)
    t = str(texto).strip().lower().replace(" ", " ")
    t = re.sub(r"\s*(views?|visualizações|likes?|comments?|comentários?)$", "", t).strip()
    mult = 1
    for suf, m in (("mi", 1e6), ("mil", 1e3), ("bi", 1e9), ("m", 1e6), ("k", 1e3), ("b", 1e9)):
        if t.endswith(suf):
            mult, t = m, t[: -len(suf)].strip()
            break
    t = t.replace(",", ".") if mult > 1 else t.replace(".", "").replace(",", "")
    try:
        return float(t) * mult
    except ValueError:
        return None


def duracao_para_segundos(texto) -> float | None:
    """'12:34' -> 754 ; '1:02:03' -> 3723."""
    if not texto or not re.fullmatch(r"\d+(:\d{1,2}){1,2}", str(texto).strip()):
        return None
    seg = 0
    for parte in str(texto).strip().split(":"):
        seg = seg * 60 + int(parte)
    return float(seg)


def duracao_iso_para_segundos(texto) -> float | None:
    """'PT1H2M3S' -> 3723 (formato da API)."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(texto or ""))
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return float(d * 86400 + h * 3600 + mi * 60 + s)


def dias_do_texto_relativo(texto) -> float | None:
    """'3 weeks ago' / 'há 2 meses' / 'Streamed 5 days ago' -> nº aproximado de dias."""
    if not texto:
        return None
    m = re.search(r"(\d+)\s+([a-zêç]+)", str(texto).lower())
    if not m:
        return None
    n, unidade = int(m.group(1)), m.group(2).rstrip("s")
    for chave, dias in UNIDADES_TEMPO.items():
        if unidade.startswith(chave.rstrip("s")):
            return n * dias
    return None


def padronizar(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in COLUNAS:
        if col not in df.columns:
            df[col] = None
    df = df[COLUNAS]
    for col in COLUNAS_NUMERICAS:
        df[col] = pd.to_numeric(df[col].map(converter_numero), errors="coerce")
    df["data_publicacao"] = pd.to_datetime(df["data_publicacao"], errors="coerce", utc=True, format="mixed")
    df["data_coleta"] = pd.to_datetime(df["data_coleta"], errors="coerce", utc=True, format="mixed")
    df["data_coleta"] = df["data_coleta"].fillna(pd.Timestamp.now(tz="UTC"))
    df["data_publicacao"] = df["data_publicacao"].dt.as_unit("us")
    df["data_coleta"] = df["data_coleta"].dt.as_unit("us")
    for col in ["tema", "fonte", "id_video", "url", "titulo", "canal", "tipo",
                "tempo_publicacao_texto", "categoria_youtube", "descricao"]:
        df[col] = df[col].astype("string").str.strip()

    # Data aproximada a partir do texto relativo, quando não há data exata
    sem_data = df["data_publicacao"].isna() & df["tempo_publicacao_texto"].notna()
    dias = df.loc[sem_data, "tempo_publicacao_texto"].map(dias_do_texto_relativo)
    df.loc[sem_data, "data_publicacao"] = df.loc[sem_data, "data_coleta"] - pd.to_timedelta(dias, unit="D")
    df["data_aproximada"] = np.where(sem_data & dias.reindex(df.index).notna(), 1,
                                     df["data_aproximada"].fillna(0))
    return df


def limpar(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Remove duplicados e inconsistências; devolve relatório do que foi feito."""
    rel = {"linhas_recebidas": len(df)}
    df = padronizar(df)
    antes = len(df)
    df = df.sort_values("data_coleta").drop_duplicates(["tema", "id_video"], keep="last")
    rel["duplicados_removidos"] = antes - len(df)

    inconsist = 0
    for col in ["visualizacoes", "curtidas", "comentarios", "duracao_seg"]:
        neg = df[col] < 0
        inconsist += int(neg.sum())
        df.loc[neg, col] = np.nan
    # curtidas maiores que visualizações são inconsistentes
    imp = df["curtidas"] > df["visualizacoes"]
    inconsist += int(imp.sum())
    df.loc[imp, "curtidas"] = np.nan
    futuro = df["data_publicacao"] > df["data_coleta"]
    inconsist += int(futuro.sum())
    df.loc[futuro, "data_publicacao"] = pd.NaT
    rel["valores_inconsistentes_anulados"] = inconsist

    sem_views = df["visualizacoes"].isna()
    rel["linhas_sem_visualizacoes_removidas"] = int(sem_views.sum())
    df = df[~sem_views]   # sem visualizações (ex.: lives agendadas) não há o que analisar

    rel["ausentes_por_coluna"] = {k: int(v) for k, v in df.isna().sum().items()}
    rel["linhas_finais"] = len(df)
    return df.reset_index(drop=True), rel


def _categoria(titulo) -> str:
    if titulo is None or pd.isna(titulo):
        return "Outros"
    t = f" {str(titulo).lower()} "
    for cat, termos in CATEGORIAS.items():
        if any(term in t for term in termos):
            return cat
    return "Outros"


def faixa_duracao(seg) -> str:
    if pd.isna(seg):
        return "Desconhecida"
    if seg <= 60:
        return "Short (≤1 min)"
    if seg < 240:
        return "Curto (1–4 min)"
    if seg <= 1200:
        return "Médio (4–20 min)"
    return "Longo (>20 min)"


def enriquecer(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cria indicadores CALCULADOS separados dos dados COLETADOS.
    Valores ausentes continuam ausentes (NaN), nunca estimados.
    """
    df = df.copy()
    df["idade_dias"] = ((df["data_coleta"] - df["data_publicacao"]).dt.total_seconds() / 86400).clip(lower=0)
    df["interacoes"] = df[["curtidas", "comentarios"]].sum(axis=1, min_count=1)
    # Fórmula da atividade: E = (Curtidas + Comentários) / Visualizações × 100
    df["engajamento"] = np.where(df["visualizacoes"] > 0, df["interacoes"] / df["visualizacoes"] * 100, np.nan)
    df["velocidade_views_dia"] = df["visualizacoes"] / (df["idade_dias"] + 1)

    tit = df["titulo"].fillna("")
    df["tamanho_titulo"] = tit.str.len()
    df["titulo_tem_numero"] = tit.str.contains(r"\d")
    df["titulo_tem_pergunta"] = tit.str.contains(r"\?")
    df["titulo_tem_emoji"] = tit.map(lambda s: bool(re.search(r"[\U0001F300-\U0001FAFF☀-➿]", s)))
    df["titulo_caixa_alta"] = tit.map(lambda s: bool(re.search(r"\b[A-ZÁÉÍÓÚÃÕÇ]{4,}\b", s)))
    df["n_hashtags"] = (tit + " " + df["descricao"].fillna("")).str.count(r"#\w+")

    df["categoria"] = df["categoria_youtube"].fillna(df["titulo"].map(_categoria))
    df["faixa_duracao"] = df["duracao_seg"].map(faixa_duracao)
    df.loc[df["tipo"] == "Short", "faixa_duracao"] = "Short (≤1 min)"
    df["duracao_min"] = df["duracao_seg"] / 60

    df["dia_semana"] = df["data_publicacao"].dt.dayofweek.map(dict(enumerate(DIAS_SEMANA)))
    # hora só faz sentido quando a data é exata
    hora = (df["data_publicacao"] - pd.Timedelta(hours=3)).dt.hour
    meia_noite_exata = df["data_publicacao"].dt.strftime("%H:%M:%S") == "00:00:00"  # data sem horário
    df["hora"] = hora.where((df["data_aproximada"] == 0) & ~meia_noite_exata)
    df.loc[df["data_aproximada"] == 1, "dia_semana"] = np.nan
    return df
