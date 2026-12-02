"""Configurações e constantes do projeto."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "dados"
PASTA_DADOS.mkdir(exist_ok=True)
CAMINHO_BANCO = PASTA_DADOS / "youtube_viral.db"

# Navegação (Playwright) — limites para evitar coleta abusiva
PAUSA_ENTRE_PAGINAS_SEG = 3.0
QTD_VIDEOS_PADRAO = 30          # vídeos por tema (todos são abertos para ler os detalhes)
SEG_POR_VIDEO = 6               # tempo médio por vídeo aberto (para a estimativa no app)

# Colunas padronizadas (toda fonte é convertida para isto)
COLUNAS = [
    "tema",                   # palavra-chave pesquisada
    "fonte",                  # navegacao | api | sintetico
    "posicao_busca",          # posição do vídeo no resultado da pesquisa
    "id_video",
    "url",
    "titulo",
    "canal",
    "tipo",                   # Vídeo | Short
    "visualizacoes",
    "curtidas",
    "comentarios",
    "duracao_seg",
    "tempo_publicacao_texto", # texto exibido pelo YouTube ("há 3 semanas")
    "data_publicacao",        # data exata (página do vídeo/API) ou aproximada (texto)
    "data_aproximada",        # 1 = calculada a partir do texto relativo
    "categoria_youtube",
    "descricao",
    "data_coleta",
]
COLUNAS_NUMERICAS = ["posicao_busca", "visualizacoes", "curtidas", "comentarios",
                     "duracao_seg", "data_aproximada"]

FAIXAS_POTENCIAL = [
    (0, 40, "Baixo"),
    (40, 60, "Moderado"),
    (60, 80, "Alto"),
    (80, 100.0001, "Muito alto"),
]
