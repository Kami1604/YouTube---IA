"""
Consulta ao YouTube por navegação automatizada (Playwright + BeautifulSoup).

Fluxo:
  1. Abre a página pública de pesquisa: youtube.com/results?search_query=<tema>
  2. Rola a página algumas vezes para carregar mais resultados.
  3. Lê os resultados (título, canal, link, visualizações, tempo, duração).
  4. (Opcional) Abre a página de cada vídeo para ler curtidas, comentários,
     data exata de publicação e categoria.

Regras éticas implementadas:
  * Consulta o robots.txt e registra no log o que ele diz para cada tipo de página.
    Páginas de vídeo (/watch) só são abertas se o robots.txt permitir.
  * Se aparecer CAPTCHA, tela de consentimento, login ou verificação de idade,
    a coleta PARA. Nada é contornado e nenhuma conta é usada.
  * Pausas entre páginas e limite de vídeos por pesquisa.
  * Só lê o que a página exibe publicamente. O que não estiver na página fica ausente.

Também roda direto no terminal:
    python -m src.coleta_navegacao --tema "Inteligência Artificial" --quantidade 20 --visivel
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib import robotparser
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from .config import PAUSA_ENTRE_PAGINAS_SEG, QTD_VIDEOS_PADRAO, RAIZ
from .tratamento import converter_numero, duracao_para_segundos

BASE = "https://www.youtube.com"
USER_AGENT_ROBOTS = "*"
SINAIS_BLOQUEIO = ("consent.youtube", "consent.google", "accounts.google", "/sorry/",
                   "captcha", "verify_age")
# hl=en e gl=BR deixam os textos em inglês (formato estável para ler os números)
PARAMS_IDIOMA = "&hl=en&gl=BR"


# ---------------------------------------------------------------- robots.txt
def carregar_robots():
    try:
        resp = requests.get(f"{BASE}/robots.txt", timeout=15)
        rp = robotparser.RobotFileParser()
        rp.parse(resp.text.splitlines())
        return rp, "robots.txt do YouTube lido."
    except requests.RequestException as exc:
        return None, f"Não foi possível ler o robots.txt ({exc})."


def situacao_robots(rp, caminho: str) -> str:
    if rp is None:
        return "desconhecido"
    return "permitido" if rp.can_fetch(USER_AGENT_ROBOTS, BASE + caminho) else "não permitido"


# ------------------------------------------------------ leitura do JSON da página
def extrair_json(html: str, variavel: str) -> dict:
    """Extrai 'var ytInitialData = {...};' (ou ytInitialPlayerResponse) do HTML."""
    m = re.search(rf"(?:var\s+)?{variavel}\s*=\s*", html)
    if not m:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(html[m.end():])
        return obj
    except json.JSONDecodeError:
        return {}


def _texto(no) -> str | None:
    """YouTube guarda textos como {'simpleText': ..} ou {'runs': [{'text': ..}]}."""
    if not isinstance(no, dict):
        return None
    if "simpleText" in no:
        return no["simpleText"]
    if "runs" in no:
        return "".join(r.get("text", "") for r in no["runs"])
    if "content" in no:
        return no["content"]
    return None


def _procurar(obj, chave: str):
    """Percorre o JSON inteiro e devolve todo dicionário guardado em `chave`."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == chave:
                yield v
            yield from _procurar(v, chave)
    elif isinstance(obj, list):
        for item in obj:
            yield from _procurar(item, chave)


def _numero_views(texto) -> float | None:
    if not texto:
        return None
    if "no views" in texto.lower():
        return 0.0
    m = re.search(r"([\d.,]+\s*[KMB]?)", texto.replace(" ", " "), re.I)
    return converter_numero(m.group(1)) if m else None


def _todos_textos(obj):
    """Todos os textos dentro de um nó (usado como plano B quando o YouTube muda os nomes dos campos)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("simpleText", "text", "content", "label") and isinstance(v, str):
                yield v
            else:
                yield from _todos_textos(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _todos_textos(item)


RE_TEMPO = re.compile(r"(\d+\s+\w+\s+ago|há\s+\d+\s+\w+)", re.I)
RE_DURACAO = re.compile(r"^\d{1,2}(:\d{2}){1,2}$")


def _ler_video_renderer(v: dict) -> dict:
    textos = list(_todos_textos(v))
    tempo = _texto(v.get("publishedTimeText"))
    if not tempo:  # plano B: qualquer texto do tipo "3 weeks ago"
        tempo = next((m.group(1) for t in textos if (m := RE_TEMPO.search(t))), None)
    dur = _texto(v.get("lengthText"))
    if not dur:    # plano B: selo de duração sobre a miniatura ("12:34")
        dur = next((t.strip() for t in textos if RE_DURACAO.match(t.strip())), None)
    return {
        "id_video": v["videoId"],
        "titulo": _texto(v.get("title")),
        "canal": _texto(v.get("ownerText")) or _texto(v.get("longBylineText")),
        "visualizacoes": _numero_views(_texto(v.get("viewCountText"))),
        "tempo_publicacao_texto": tempo,
        "duracao_seg": duracao_para_segundos(dur),
        "descricao": " ".join(filter(None, (_texto(s.get("snippetText")) for s in
                                            v.get("detailedMetadataSnippets", [])))) or None,
        "tipo": "Vídeo",
    }


def _ler_short(s: dict, chave: str) -> dict | None:
    if chave == "reelItemRenderer":
        vid, titulo, views = s.get("videoId"), _texto(s.get("headline")), _texto(s.get("viewCountText"))
    else:
        try:
            vid = s["onTap"]["innertubeCommand"]["reelWatchEndpoint"]["videoId"]
        except (KeyError, TypeError):
            return None
        meta = s.get("overlayMetadata", {})
        titulo, views = _texto(meta.get("primaryText")), _texto(meta.get("secondaryText"))
    if not vid:
        return None
    return {"id_video": vid, "titulo": titulo, "canal": None, "visualizacoes": _numero_views(views),
            "tempo_publicacao_texto": None, "duracao_seg": None, "descricao": None, "tipo": "Short"}


def ler_resultados_json(dados: dict) -> list[dict]:
    """
    Lê vídeos comuns (videoRenderer) e Shorts (shortsLockupViewModel / reelItemRenderer)
    NA ORDEM em que aparecem na pesquisa.
    """
    videos = []

    def andar(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "videoRenderer" and isinstance(v, dict) and "videoId" in v:
                    videos.append(_ler_video_renderer(v))
                elif k in ("shortsLockupViewModel", "reelItemRenderer") and isinstance(v, dict):
                    item = _ler_short(v, k)
                    if item:
                        videos.append(item)
                else:
                    andar(v)
        elif isinstance(obj, list):
            for item in obj:
                andar(item)

    andar(dados)
    return videos


def ler_resultados_dom(html: str) -> list[dict]:
    """Plano B: lê os vídeos carregados pela rolagem direto do HTML renderizado."""
    soup = BeautifulSoup(html, "html.parser")
    videos = []
    for r in soup.select("ytd-video-renderer"):
        a = r.select_one("a#video-title")
        if not a or "v=" not in a.get("href", ""):
            continue
        meta = [s.get_text(strip=True) for s in r.select("#metadata-line span.inline-metadata-item")]
        dur = r.select_one("badge-shape .badge-shape-wiz__text, ytd-thumbnail-overlay-time-status-renderer #text, "
                           "ytd-thumbnail-overlay-time-status-renderer span")
        canal = r.select_one("ytd-channel-name a")
        videos.append({
            "id_video": re.search(r"v=([\w-]{11})", a["href"]).group(1),
            "titulo": a.get("title") or a.get_text(strip=True),
            "canal": canal.get_text(strip=True) if canal else None,
            "visualizacoes": _numero_views(next((m for m in meta if "view" in m.lower()), None)),
            "tempo_publicacao_texto": next((m for m in meta if "ago" in m.lower()), None),
            "duracao_seg": duracao_para_segundos(dur.get_text(strip=True)) if dur else None,
            "descricao": None, "tipo": "Vídeo",
        })
    return videos


def ler_pagina_video(html: str) -> dict:
    """Lê dados da página do vídeo: data exata, categoria, duração, views, curtidas, comentários."""
    player = extrair_json(html, "ytInitialPlayerResponse")
    detalhes = player.get("videoDetails", {})
    micro = player.get("microformat", {}).get("playerMicroformatRenderer", {})
    out = {
        "visualizacoes": converter_numero(detalhes.get("viewCount")),
        "duracao_seg": converter_numero(detalhes.get("lengthSeconds")),
        "canal": detalhes.get("author"),
        "descricao": detalhes.get("shortDescription"),
        "data_publicacao": micro.get("publishDate") or micro.get("uploadDate"),
        "categoria_youtube": micro.get("category"),
        "curtidas": converter_numero(micro.get("likeCount")) if micro.get("likeCount") else None,
        "comentarios": None,
    }
    if out["curtidas"] is None:
        for padrao in (r"along with ([\d,]+) other (?:person|people)",
                       r'"accessibilityText":"([\d,]+) likes"',
                       r'"likeCount":"?(\d+)'):
            m = re.search(padrao, html)
            if m:
                out["curtidas"] = converter_numero(m.group(1))
                break
    for padrao in (r'"commentCount":\{"simpleText":"([^"]+)"',
                   r'"text":"Comments"\}\]\},"contextualInfo":\{"runs":\[\{"text":"([^"]+)"',
                   r"([\d,]+)\s+Comments"):
        m = re.search(padrao, html)
        if m:
            out["comentarios"] = converter_numero(m.group(1))
            break
    return out


# ------------------------------------------------------------------ navegação
def _bloqueado(pagina) -> bool:
    url = pagina.url.lower()
    if any(s in url for s in SINAIS_BLOQUEIO):
        return True
    return pagina.locator("form[action*='consent'], iframe[src*='recaptcha']").count() > 0


def _unicos(videos: list[dict]) -> list[dict]:
    """Remove repetidos mantendo a ordem do resultado da pesquisa."""
    saida, vistos = [], set()
    for v in videos:
        if v["id_video"] not in vistos:
            vistos.add(v["id_video"])
            saida.append(v)
    return saida


def pesquisar(tema: str, quantidade: int = QTD_VIDEOS_PADRAO, visivel: bool = False) -> tuple[list[dict], list[str]]:
    """Pesquisa `tema` e devolve os `quantidade` primeiros vídeos, cada um aberto para ler os detalhes."""
    from playwright.sync_api import sync_playwright

    log = []
    rp, msg = carregar_robots()
    log.append(msg)
    log.append(f"robots.txt para robôs genéricos — /results (pesquisa): {situacao_robots(rp, '/results')}; "
               f"/watch (vídeo): {situacao_robots(rp, '/watch?v=x')}.")
    agora = datetime.now(timezone.utc).isoformat()
    url_busca = f"{BASE}/results?search_query={quote_plus(tema)}{PARAMS_IDIOMA}"

    with sync_playwright() as pw:
        nav = pw.chromium.launch(headless=not visivel)
        pagina = nav.new_context(locale="en-US", viewport={"width": 1280, "height": 900}).new_page()
        pagina.goto(url_busca, wait_until="domcontentloaded", timeout=45000)
        time.sleep(PAUSA_ENTRE_PAGINAS_SEG)
        if _bloqueado(pagina):
            log.append("O YouTube pediu consentimento/verificação/CAPTCHA. Coleta interrompida (não contornamos).")
            nav.close()
            return [], log

        # 1) Lista de resultados: rola a página até ter a quantidade pedida
        videos = _unicos(ler_resultados_json(extrair_json(pagina.content(), "ytInitialData")))
        rolagens, limite_rolagens = 0, quantidade // 10 + 3
        while len(videos) < quantidade and rolagens < limite_rolagens:
            pagina.mouse.wheel(0, 6000)
            time.sleep(PAUSA_ENTRE_PAGINAS_SEG)
            rolagens += 1
            videos = _unicos(videos + ler_resultados_dom(pagina.content()))
        videos = videos[:quantidade]
        log.append(f"Pesquisa: {len(videos)} vídeos selecionados ({rolagens} rolagens da página).")

        for pos, v in enumerate(videos, start=1):
            v.update(tema=tema, fonte="navegacao", posicao_busca=pos, data_coleta=agora,
                     url=f"{BASE}/{'shorts/' if v['tipo'] == 'Short' else 'watch?v='}{v['id_video']}",
                     curtidas=None, comentarios=None, data_publicacao=None, categoria_youtube=None)

        # 2) Abre cada vídeo: curtidas, comentários, data exata, categoria, canal, duração
        if situacao_robots(rp, "/watch?v=x") != "permitido":
            log.append("Páginas de vídeo não foram abertas: o robots.txt não permite ou não pôde ser lido.")
        else:
            abertos = 0
            for v in videos:
                try:
                    pagina.goto(f"{BASE}/watch?v={v['id_video']}{PARAMS_IDIOMA}",
                                wait_until="domcontentloaded", timeout=45000)
                    time.sleep(PAUSA_ENTRE_PAGINAS_SEG)
                    if _bloqueado(pagina):
                        log.append("Verificação exigida na página do vídeo. Detalhamento interrompido.")
                        break
                    if "/shorts/" not in pagina.url:    # no Shorts a rolagem pula para o próximo vídeo
                        pagina.mouse.wheel(0, 800)      # faz o contador de comentários carregar
                        time.sleep(2)
                    det = ler_pagina_video(pagina.content())
                    for k, val in det.items():
                        if val is not None and (v.get(k) is None or k in ("visualizacoes", "duracao_seg")):
                            v[k] = val
                    abertos += 1
                except Exception as exc:  # um vídeo com problema não derruba a coleta
                    log.append(f"{v['id_video']}: erro ao ler a página ({type(exc).__name__}).")
            n_shorts = sum(1 for v in videos if v["tipo"] == "Short")
            def conta(c):
                return sum(1 for v in videos if v.get(c) is not None)
            log.append(f"Vídeos abertos: {abertos} de {len(videos)} ({n_shorts} Shorts). "
                       f"Com curtidas: {conta('curtidas')} · comentários: {conta('comentarios')} · "
                       f"data: {conta('data_publicacao')} · duração: {conta('duracao_seg')}.")
        nav.close()

    log.append(f"Total: {len(videos)} vídeos para '{tema}'.")
    return videos, log


def pesquisar_em_subprocesso(tema: str, quantidade: int, visivel: bool) -> tuple[list[dict], list[str]]:
    """Roda em processo separado (evita conflito do Playwright com o Streamlit no Windows)."""
    cmd = [sys.executable, "-m", "src.coleta_navegacao", "--tema", tema, "--quantidade", str(quantidade), "--json"]
    if visivel:
        cmd.append("--visivel")
    proc = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", timeout=3600)
    if proc.returncode != 0:
        return [], [f"Erro na coleta:\n{proc.stderr[-2000:]}"]
    saida = json.loads(proc.stdout.strip().splitlines()[-1])
    return saida["linhas"], saida["log"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Consulta à pesquisa pública do YouTube")
    ap.add_argument("--tema", required=True)
    ap.add_argument("--quantidade", type=int, default=QTD_VIDEOS_PADRAO, help="vídeos por tema")
    ap.add_argument("--visivel", action="store_true", help="mostra o navegador")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    linhas, log = pesquisar(a.tema, a.quantidade, a.visivel)
    if a.json:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"linhas": linhas, "log": log}, ensure_ascii=False, default=str))
    else:
        print("\n".join(log))
        for l in linhas:
            print(l["posicao_busca"], l["visualizacoes"], l["curtidas"], l["comentarios"], l["titulo"])
