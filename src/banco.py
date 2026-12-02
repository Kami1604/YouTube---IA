"""Armazenamento em SQLite."""
from __future__ import annotations

import sqlite3

import pandas as pd

from .config import CAMINHO_BANCO, COLUNAS, COLUNAS_NUMERICAS

SQL_CRIAR = f"""
CREATE TABLE IF NOT EXISTS videos (
    {", ".join(f"{c} REAL" if c in COLUNAS_NUMERICAS else f"{c} TEXT" for c in COLUNAS)},
    PRIMARY KEY (tema, id_video)
);
CREATE TABLE IF NOT EXISTS log_coletas (
    data TEXT DEFAULT CURRENT_TIMESTAMP,
    tema TEXT, fonte TEXT, mensagem TEXT
);
"""


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(CAMINHO_BANCO)
    con.executescript(SQL_CRIAR)
    return con


def salvar(df: pd.DataFrame) -> int:
    """Insere ou atualiza (upsert) vídeos. Retorna nº de linhas gravadas."""
    if df.empty:
        return 0
    dados = df[COLUNAS].copy()
    for c in ("data_publicacao", "data_coleta"):
        dados[c] = pd.to_datetime(dados[c], utc=True, errors="coerce").dt.strftime("%Y-%m-%dT%H:%M:%S%z")
    dados = dados.astype(object).where(dados.notna(), None)
    marcadores = ", ".join("?" * len(COLUNAS))
    with conectar() as con:
        con.executemany(f"INSERT OR REPLACE INTO videos ({', '.join(COLUNAS)}) VALUES ({marcadores})",
                        dados.itertuples(index=False, name=None))
    return len(dados)


def registrar_log(tema: str, fonte: str, mensagens: list[str]) -> None:
    with conectar() as con:
        con.executemany("INSERT INTO log_coletas (tema, fonte, mensagem) VALUES (?, ?, ?)",
                        [(tema, fonte, m) for m in mensagens])


def carregar(incluir_sinteticos: bool = True) -> pd.DataFrame:
    with conectar() as con:
        df = pd.read_sql("SELECT * FROM videos", con)
    if not incluir_sinteticos:
        df = df[df["fonte"] != "sintetico"]
    return df


def carregar_log() -> pd.DataFrame:
    with conectar() as con:
        return pd.read_sql("SELECT * FROM log_coletas ORDER BY data DESC", con)


def apagar(fonte: str | None = None) -> None:
    with conectar() as con:
        if fonte:
            con.execute("DELETE FROM videos WHERE fonte = ?", (fonte,))
        else:
            con.execute("DELETE FROM videos")
