"""
YouTube Viral Intelligence — Dashboard Streamlit
Execute com:  streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src import banco, coleta_api, estatistica as est, graficos as gr, indice_viral, oportunidades as op, relatorio
from src.coleta_navegacao import pesquisar_em_subprocesso
from src.config import QTD_VIDEOS_PADRAO, SEG_POR_VIDEO
from src.dados_sinteticos import gerar as gerar_sinteticos
from src.tratamento import enriquecer, limpar

st.set_page_config(page_title="YouTube Viral Intelligence", page_icon="▶️", layout="wide")


def br(v, casas=0):
    if v is None or pd.isna(v):
        return "n/d"
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


@st.cache_data(show_spinner=False)
def preparar(bruto: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df, rel = limpar(bruto)
    if df.empty:
        return df, rel
    return indice_viral.calcular(enriquecer(df)), rel


def recarregar():
    st.cache_data.clear()
    st.rerun()


# ---------------------------------------------------------------- barra lateral
st.sidebar.title("▶️ YouTube Viral Intelligence")
st.sidebar.caption("Análise de tendências do YouTube com Python")
incluir_sint = st.sidebar.toggle("Incluir dados sintéticos de teste", value=True)

bruto = banco.carregar(incluir_sinteticos=incluir_sint)
df_total, rel_limpeza = preparar(bruto)
temas_disp = sorted(df_total["tema"].dropna().unique()) if not df_total.empty else []
temas_sel = st.sidebar.multiselect("Temas analisados", temas_disp, default=temas_disp)
df = df_total[df_total["tema"].isin(temas_sel)] if temas_sel else df_total

if not df.empty and (df["fonte"] == "sintetico").any():
    st.warning("⚠️ Parte dos dados exibidos é **sintética** (gerada só para testar o sistema). "
               "Desative-os na barra lateral antes de responder o desafio.")

abas = st.tabs(["🔎 Pesquisa", "📊 Visão geral", "🏆 Ranking", "📐 Análise estatística",
                "🔥 Mapas de calor", "💡 Oportunidades", "📝 Desafio e relatório", "🗃️ Dados"])

# ============================================================ 1. PESQUISA
with abas[0]:
    st.header("Pesquisar no YouTube")
    st.info("Pesquise **pelo menos três assuntos diferentes**. Cada pesquisa fica salva no SQLite "
            "(`dados/youtube_viral.db`) e é somada às anteriores.")
    tema = st.text_input("Assuntos pesquisados (separe por vírgula)",
                         placeholder="Ex.: Inteligência Artificial, Receitas fáceis, Treino em casa")
    temas = list(dict.fromkeys(t.strip() for t in tema.split(",") if t.strip()))
    if len(temas) > 1:
        st.caption(f"{len(temas)} temas serão pesquisados um após o outro: " + " → ".join(temas))
    metodo = st.radio("Método", ["Navegação na página pública de pesquisa (Playwright)",
                                 "YouTube Data API (chave gratuita, opcional)",
                                 "Gerar dados sintéticos (só para testar)"])

    if metodo.startswith("Navegação"):
        c1, c2 = st.columns([3, 1])
        quantidade = c1.slider("Quantidade de vídeos por tema", 10, 80, QTD_VIDEOS_PADRAO, step=5,
                               help="O robô pega os N primeiros resultados da pesquisa e abre cada um.")
        visivel = c2.checkbox("Mostrar o navegador", value=True,
                              help="Bom para a apresentação: dá para ver o robô navegando.")
        if temas:
            minutos = len(temas) * (quantidade * SEG_POR_VIDEO + 30) / 60
            st.caption(f"Serão coletados até **{len(temas) * quantidade} vídeos** "
                       f"({len(temas)} tema(s) × {quantidade}). Tempo estimado: **~{minutos:.0f} min**.")
        st.caption("O robô consulta o robots.txt e registra o resultado no log. Se aparecer CAPTCHA, "
                   "tela de consentimento ou login, ele para — nada é contornado.")
        if st.button("Pesquisar", type="primary", disabled=not temas):
            progresso = st.progress(0.0)
            for i, t in enumerate(temas, start=1):
                with st.status(f"[{i}/{len(temas)}] Pesquisando '{t}'...", expanded=True) as status:
                    linhas, log = pesquisar_em_subprocesso(t, quantidade, visivel)
                    banco.registrar_log(t, "navegacao", log)
                    for m in log:
                        st.write("•", m)
                    if linhas:
                        n = banco.salvar(limpar(pd.DataFrame(linhas))[0])
                        status.update(label=f"✅ '{t}': {n} vídeos salvos", state="complete", expanded=False)
                    else:
                        status.update(label=f"⚠️ '{t}': nenhum vídeo coletado (veja o log)", state="error")
                progresso.progress(i / len(temas))
            st.cache_data.clear()
            st.success("Coleta concluída. Clique em **🔄 Atualizar painéis** para ver os resultados.")

    elif metodo.startswith("YouTube Data API"):
        st.caption("Método oficial do Google. Chave em console.cloud.google.com → ativar 'YouTube Data API v3' "
                   "→ Credenciais → Chave de API. A chave fica só nesta sessão.")
        chave = st.text_input("Chave da API", type="password")
        maximo = st.slider("Quantidade de vídeos por tema", 10, 50, 30, step=5)
        if st.button("Pesquisar", type="primary", disabled=not (temas and chave)):
            try:
                for t in temas:
                    n = banco.salvar(limpar(coleta_api.pesquisar(t, chave, maximo))[0])
                    banco.registrar_log(t, "api", [f"{n} vídeos"])
                    st.write(f"✅ {t}: {n} vídeos")
                recarregar()
            except coleta_api.ErroAPI as e:
                st.error(f"A API recusou a consulta: {e}")

    else:
        temas_teste = st.text_input("Temas (separados por vírgula)", "Inteligência Artificial, Culinária, Fitness")
        if st.button("Gerar dados de teste"):
            banco.salvar(gerar_sinteticos([t.strip() for t in temas_teste.split(",") if t.strip()]))
            recarregar()

    with st.expander("Histórico de pesquisas (log)"):
        st.dataframe(banco.carregar_log(), width="stretch", hide_index=True)
    if st.button("🔄 Atualizar painéis"):
        recarregar()

if df.empty:
    for aba in abas[1:]:
        with aba:
            st.info("Ainda não há dados. Faça uma pesquisa na primeira aba.")
    st.stop()

# ============================================================ 2. VISÃO GERAL
with abas[1]:
    st.header("Visão geral")
    c = st.columns(4)
    c[0].metric("Vídeos encontrados", br(len(df)))
    c[1].metric("Total de visualizações", br(df["visualizacoes"].sum()))
    c[2].metric("Média de visualizações", br(df["visualizacoes"].mean()))
    c[3].metric("Engajamento médio", "n/d" if df["engajamento"].isna().all() else f"{br(df['engajamento'].mean(), 2)}%",
                help="(curtidas + comentários) / visualizações × 100 — só para vídeos com esses dados")
    c = st.columns(4)
    c[0].metric("Temas pesquisados", df["tema"].nunique())
    c[1].metric("Canais encontrados", df["canal"].nunique())
    c[2].metric("Mediana de visualizações", br(df["visualizacoes"].median()))
    c[3].metric("Shorts", br((df["tipo"] == "Short").sum()))

    col1, col2 = st.columns(2)
    col1.plotly_chart(gr.pizza_potencial(df), width="stretch")
    col2.plotly_chart(gr.pizza_views_tema(df), width="stretch")
    col1, col2 = st.columns(2)
    col1.plotly_chart(gr.pizza_formato(df), width="stretch")
    col2.plotly_chart(gr.pizza_categoria(df), width="stretch")
    st.plotly_chart(gr.boxplot_grupos(df, "tema", "visualizacoes"), width="stretch")

    st.subheader("Dados coletados, ausentes e calculados")
    cols = ["titulo", "canal", "visualizacoes", "curtidas", "comentarios", "duracao_seg",
            "data_publicacao", "categoria_youtube"]
    st.dataframe(pd.DataFrame({"Coletados": df[cols].notna().sum(), "Ausentes": df[cols].isna().sum()}),
                 width="stretch")
    st.caption(f"Datas aproximadas (calculadas de \"há X semanas\"): {int(df['data_aproximada'].sum())}. "
               "Calculados pelo sistema: engajamento, visualizações/dia, faixa de duração, índice viral.")

# ============================================================ 3. RANKING
with abas[2]:
    st.header("Ranking")
    opcoes = ["indice_viral", "visualizacoes", "velocidade_views_dia", "engajamento", "curtidas", "comentarios"]
    crit = st.selectbox("Ordenar por", opcoes, format_func=gr.nome)
    n = st.slider("Quantidade", 5, 50, 15)
    st.plotly_chart(gr.ranking(df, crit, n), width="stretch")
    st.dataframe(
        df.sort_values(crit, ascending=False).head(n)[
            ["tema", "titulo", "canal", "visualizacoes", "curtidas", "comentarios", "engajamento",
             "duracao_min", "idade_dias", "indice_viral", "potencial", "url"]].round(2),
        width="stretch", hide_index=True,
        column_config={"url": st.column_config.LinkColumn("Link"),
                       "indice_viral": st.column_config.ProgressColumn("Índice viral", min_value=0, max_value=100)})

    st.subheader("Canais encontrados")
    canais = (df.dropna(subset=["canal"]).groupby("canal")
              .agg(videos=("id_video", "count"), temas=("tema", lambda s: ", ".join(sorted(set(s)))),
                   views_total=("visualizacoes", "sum"), views_mediana=("visualizacoes", "median"),
                   indice_medio=("indice_viral", "mean"))
              .sort_values("views_total", ascending=False))
    st.dataframe(canais.round(1), width="stretch")

    st.subheader("Comparação de métricas por tema")
    st.dataframe(df.groupby("tema").agg(
        videos=("id_video", "count"), views_mediana=("visualizacoes", "median"),
        views_max=("visualizacoes", "max"), curtidas_mediana=("curtidas", "median"),
        comentarios_mediana=("comentarios", "median"), engajamento_mediano=("engajamento", "median"),
        views_por_dia=("velocidade_views_dia", "median"), indice_medio=("indice_viral", "mean")).round(2),
        width="stretch")
    with st.expander("Como o índice de potencial viral é calculado"):
        st.markdown(indice_viral.__doc__)

# ============================================================ 4. ESTATÍSTICA
with abas[3]:
    st.header("Análise estatística (SciPy)")
    st.subheader("Estatística descritiva")
    st.dataframe(est.tabela_resumo(df).round(2), width="stretch")
    nt = est.teste_normalidade(df["visualizacoes"])
    if "normal" in nt:
        st.caption(f"Normalidade das visualizações ({nt['teste']}): p = {nt['p']:.4f} "
                   f"({'normal' if nt['normal'] else 'não normal'}); após log: p = {nt['p_log']:.4f}. "
                   "Visualizações costumam ser muito assimétricas, por isso usamos testes não paramétricos.")

    st.subheader("Distribuições")
    col1, col2 = st.columns(2)
    col1.plotly_chart(gr.distribuicao(df, "visualizacoes"), width="stretch")
    if df["engajamento"].notna().sum() >= 5:
        col2.plotly_chart(gr.distribuicao(df, "engajamento", log=False), width="stretch")

    st.subheader("Correlações")
    r, p = est.correlacoes(df)
    if not r.empty:
        st.plotly_chart(gr.heatmap_correlacao(r, p), width="stretch")
    num = [c for c in est.METRICAS if df[c].notna().sum() >= 5]
    if len(num) >= 2:
        col1, col2 = st.columns(2)
        x = col1.selectbox("Eixo X", num, index=num.index("duracao_min") if "duracao_min" in num else 0,
                           format_func=gr.nome)
        y = col2.selectbox("Eixo Y", num, index=0, format_func=gr.nome)
        st.plotly_chart(gr.dispersao(df, x, y), width="stretch")

    st.subheader("Valores atípicos")
    out = est.outliers(df, "visualizacoes")
    st.write(f"{len(out)} vídeos atípicos em visualizações (IQR de Tukey ou z-score robusto > 3,5).")
    st.dataframe(out[["tema", "titulo", "canal", "visualizacoes", "z_robusto", "url"]].round(2),
                 width="stretch", hide_index=True,
                 column_config={"url": st.column_config.LinkColumn("Link")})

    st.subheader("Comparação entre grupos")
    col1, col2 = st.columns([3, 2])
    col1.plotly_chart(gr.boxplot_grupos(df, "faixa_duracao", "visualizacoes"), width="stretch")
    col2.plotly_chart(gr.pizza_views_formato(df), width="stretch")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Faixas de duração diferem? (Kruskal-Wallis)**")
        st.json(est.comparar_varios_grupos(df, "faixa_duracao", "visualizacoes"))
    with col2:
        st.markdown("**Temas diferem? (Kruskal-Wallis)**")
        st.json(est.comparar_varios_grupos(df, "tema", "visualizacoes"))

# ============================================================ 5. MAPAS DE CALOR
with abas[4]:
    st.header("Mapas de calor")
    st.caption("⚠️ Os mapas mostram associações observadas na amostra, **não relações de causa e efeito**.")
    mets = [c for c in ["visualizacoes", "curtidas", "comentarios", "engajamento",
                        "velocidade_views_dia", "indice_viral"] if df[c].notna().any()]
    st.plotly_chart(gr.heatmap(gr.tabela_tema_metricas(df, mets),
                               "Comparação de temas — mediana normalizada (0 = menor tema, 100 = maior)", ".0f"),
                    width="stretch")
    col1, col2 = st.columns(2)
    col1.plotly_chart(gr.heatmap(gr.tabela_tema_potencial(df), "Desempenho: % de vídeos por faixa de potencial",
                                 ".0f", "Blues"), width="stretch")
    col2.plotly_chart(gr.heatmap(gr.tabela_tema_duracao(df), "Visualizações medianas: tema x duração", ".3s"),
                      width="stretch")
    st.plotly_chart(gr.heatmap(gr.tabela_tema_categoria(df), "Categoria de conteúdo x tema — índice viral mediano"),
                    width="stretch")
    dh = gr.tabela_dia_hora(df)
    if dh.empty:
        st.info("Dia/horário de publicação: precisa de datas exatas (abra os vídeos na coleta).")
    else:
        col1, col2 = st.columns(2)
        col1.plotly_chart(gr.heatmap(dh, "Dia e horário de publicação (Brasília) — índice viral mediano"),
                          width="stretch")
        col2.plotly_chart(gr.heatmap(gr.contagem_dia_hora(df), "Vídeos publicados por dia e hora", ".0f", "Greens"),
                          width="stretch")
    st.caption("Categoria: a oficial do YouTube quando disponível; senão, classificação automática pelo título.")

# ============================================================ 6. OPORTUNIDADES
with abas[5]:
    st.header("Oportunidades de replicação (com conteúdo original)")
    top, _ = op.top_quartil(df)
    col1, col2 = st.columns(2)
    pal = op.palavras_sem_tema(top)
    if not pal.empty:
        col1.plotly_chart(gr.barras_frequencia(pal, "Assuntos recorrentes nos títulos do top 25%"),
                          width="stretch")
    hs = op.hashtags(top["titulo"].fillna("") + " " + top["descricao"].fillna(""), 15)
    if not hs.empty:
        col2.plotly_chart(gr.barras_frequencia(hs, "Hashtags recorrentes no top 25%"), width="stretch")

    st.subheader("Formatos de conteúdo")
    col1, col2 = st.columns(2)
    col1.plotly_chart(gr.pizza_formato(top, "Duração dos vídeos no top 25%"), width="stretch")
    col2.plotly_chart(gr.pizza_formato(df[~df.index.isin(top.index)], "Duração dos demais 75%"),
                      width="stretch")
    st.dataframe(pd.crosstab(df["faixa_duracao"], df["potencial"], normalize="index").mul(100).round(1),
                 width="stretch")
    st.subheader("Características dos vídeos de melhor desempenho")
    st.dataframe(op.comparar_caracteristicas(df), width="stretch")
    st.subheader("Propostas de novos conteúdos originais")
    for s in op.sugestoes(df):
        st.markdown(f"- {s}")

# ============================================================ 7. DESAFIO
with abas[6]:
    st.header("Desafio de interpretação")
    if df["tema"].nunique() < 3:
        st.warning("A atividade pede pelo menos **três assuntos diferentes**.")
    for i, (perg, resp) in enumerate(relatorio.respostas_desafio(df).items()):
        st.markdown(f"**{perg}**")
        st.markdown(resp)
        st.text_area("Comentário do grupo", key=f"resp_{i}", label_visibility="collapsed",
                     placeholder="Escreva aqui a interpretação do grupo...")
    st.download_button("⬇️ Baixar relatório estatístico (.md)", relatorio.gerar_markdown(df, rel_limpeza),
                       "relatorio_youtube.md", "text/markdown")

# ============================================================ 8. DADOS
with abas[7]:
    st.header("Dados coletados e calculados")
    st.json(rel_limpeza, expanded=False)
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button("⬇️ Baixar CSV", df.to_csv(index=False).encode("utf-8-sig"), "dados_youtube.csv", "text/csv")
    col1, col2 = st.columns(2)
    if col1.button("Apagar dados sintéticos"):
        banco.apagar("sintetico")
        recarregar()
    if col2.button("Apagar TODOS os dados"):
        banco.apagar()
        recarregar()
