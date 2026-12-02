"""
Alternativa oficial: YouTube Data API v3 (chave gratuita no Google Cloud).

Não é obrigatória na atividade, mas é o método 100% dentro das regras do
YouTube e traz curtidas/comentários/duração/data exata de todos os vídeos.
Cota gratuita: 10.000 unidades/dia; cada pesquisa custa ~101 unidades.

Como obter a chave (5 minutos):
  1. https://console.cloud.google.com -> criar projeto
  2. "APIs e serviços" -> "Biblioteca" -> ativar "YouTube Data API v3"
  3. "Credenciais" -> "Criar credenciais" -> "Chave de API"
"""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import requests

from .tratamento import duracao_iso_para_segundos

URL = "https://www.googleapis.com/youtube/v3"
CATEGORIAS = {
    "1": "Film & Animation", "2": "Autos & Vehicles", "10": "Music", "15": "Pets & Animals",
    "17": "Sports", "19": "Travel & Events", "20": "Gaming", "22": "People & Blogs",
    "23": "Comedy", "24": "Entertainment", "25": "News & Politics", "26": "Howto & Style",
    "27": "Education", "28": "Science & Technology", "29": "Nonprofits & Activism",
}


class ErroAPI(Exception):
    pass


def _get(recurso: str, params: dict) -> dict:
    dados = requests.get(f"{URL}/{recurso}", params=params, timeout=30).json()
    if "error" in dados:
        raise ErroAPI(dados["error"].get("message"))
    return dados


def pesquisar(tema: str, chave: str, maximo: int = 50, regiao: str = "BR") -> pd.DataFrame:
    busca = _get("search", {"part": "snippet", "q": tema, "type": "video", "maxResults": min(maximo, 50),
                            "regionCode": regiao, "relevanceLanguage": "pt", "key": chave})
    ids = [i["id"]["videoId"] for i in busca.get("items", [])]
    if not ids:
        return pd.DataFrame()
    det = _get("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(ids), "key": chave})
    por_id = {v["id"]: v for v in det.get("items", [])}
    agora = datetime.now(timezone.utc).isoformat()
    linhas = []
    for pos, vid in enumerate(ids, start=1):
        v = por_id.get(vid)
        if not v:
            continue
        sn, st, cd = v["snippet"], v.get("statistics", {}), v["contentDetails"]
        dur = duracao_iso_para_segundos(cd.get("duration"))
        linhas.append({
            "tema": tema, "fonte": "api", "posicao_busca": pos, "id_video": vid,
            "url": f"https://www.youtube.com/watch?v={vid}", "titulo": sn.get("title"),
            "canal": sn.get("channelTitle"),
            "tipo": "Short" if dur is not None and dur <= 60 else "Vídeo",
            "visualizacoes": st.get("viewCount"),
            "curtidas": st.get("likeCount"),            # ausente se o canal ocultou
            "comentarios": st.get("commentCount"),      # ausente se comentários desativados
            "duracao_seg": dur, "tempo_publicacao_texto": None,
            "data_publicacao": sn.get("publishedAt"), "data_aproximada": 0,
            "categoria_youtube": CATEGORIAS.get(sn.get("categoryId"), sn.get("categoryId")),
            "descricao": sn.get("description"), "data_coleta": agora,
        })
    return pd.DataFrame(linhas)
