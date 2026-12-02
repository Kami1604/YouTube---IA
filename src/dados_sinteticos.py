"""
Gera dados SINTÉTICOS apenas para testar o sistema sem internet.
Ficam marcados com fonte='sintetico' e o app mostra um aviso.
NUNCA use estes dados nas respostas do desafio de interpretação.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

TITULOS = [
    "Como usar {t} em 10 minutos (passo a passo)",
    "TOP 7 erros sobre {t} que você comete",
    "{t}: vale a pena em 2026? Review completo",
    "Entenda {t} de uma vez por todas",
    "Testei {t} por 30 dias e isso aconteceu 😱",
    "{t} #shorts",
    "Meu dia a dia com {t} | vlog",
]


def gerar(temas: list[str], n_por_tema: int = 40, semente: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(semente)
    agora = datetime.now(timezone.utc)
    linhas = []
    for i, tema in enumerate(temas):
        escala = rng.uniform(0.4, 2.5)
        for j in range(n_por_tema):
            titulo = rng.choice(TITULOS).format(t=tema)
            short = "#shorts" in titulo
            dur = float(rng.integers(15, 60)) if short else float(np.round(rng.lognormal(6.4, 0.8)))
            idade = float(rng.uniform(1, 700))
            views = float(np.round(rng.lognormal(10.5, 1.6) * escala * (1.5 if short else 1)))
            linhas.append({
                "tema": tema, "fonte": "sintetico", "posicao_busca": j + 1, "id_video": f"S{i}{j:03d}",
                "url": f"https://exemplo.invalid/{i}/{j}", "titulo": titulo,
                "canal": f"Canal {rng.integers(1, 20)}", "tipo": "Short" if short else "Vídeo",
                "visualizacoes": views,
                "curtidas": float(np.round(views * rng.uniform(0.01, 0.07))),
                "comentarios": float(np.round(views * rng.uniform(0.0005, 0.006))),
                "duracao_seg": dur, "tempo_publicacao_texto": None,
                "data_publicacao": (agora - timedelta(days=idade, hours=float(rng.integers(0, 24)))).isoformat(),
                "data_aproximada": 0,
                "categoria_youtube": rng.choice(["Education", "Science & Technology", "Howto & Style",
                                                 "Entertainment", "People & Blogs"]),
                "descricao": f"Vídeo sobre {tema}. #{tema.replace(' ', '').lower()}",
                "data_coleta": agora.isoformat(),
            })
    return pd.DataFrame(linhas)
