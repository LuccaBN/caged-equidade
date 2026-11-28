"""Painel: Equidade no Emprego Formal (Novo CAGED) - ODS 5 e ODS 18.

Executar localmente:   streamlit run dashboard/app.py
Publicação:            Streamlit Community Cloud (arquivo principal: dashboard/app.py)
"""
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import dados
import regras as R

st.set_page_config(page_title="Equidade no Emprego Formal | Novo CAGED",
                   page_icon="📊", layout="wide")

# Esconde elementos da interface do Streamlit que só existem em inglês
# (menu do desenvolvedor, indicador "Running" e barra de ferramentas das tabelas)
st.markdown("""
<style>
[data-testid="stStatusWidget"], [data-testid="stElementToolbar"],
[data-testid="stToolbar"], [data-testid="stMainMenu"] {display: none !important;}
</style>
""", unsafe_allow_html=True)
# Gráficos sem a barra de ferramentas do Plotly (dicas em inglês)
CONFIG_GRAFICO = {"displayModeBar": False, "locale": "pt-BR"}

# ------------------------------------------------------------------ cores
# Categóricas em ordem fixa (a cor acompanha a categoria, nunca a posição)
CORES_GRUPO = {"Homem branco": "#257de0", "Mulher branca": "#f47230",
               "Homem negro": "#00b894", "Mulher negra": "#f2a600", "Outros": "#9c9c9c"}
CORES_SEXO = {"Homem": "#257de0", "Mulher": "#f47230", "Não Identificado": "#9c9c9c"}
CORES_RACA = {"Branca": "#257de0", "Preta": "#f47230", "Parda": "#00b894",
              "Amarela": "#f2a600", "Indígena": "#ee7fac",
              "Não informada": "#9c9c9c", "Não Identificado": "#c4c4c4"}
NAO_INFORMADO = {"Não Identificado", "Não informada", "Não informado", "Outros"}


def estilo(fig, altura=380, legenda=True):
    fig.update_layout(
        template="plotly_white", height=altura, barcornerradius=4, bargap=0.25,
        bargroupgap=0.08, margin=dict(l=10, r=10, t=40, b=10),
        font=dict(size=13, color="#191919"), hoverlabel=dict(bgcolor="white"),
        separators=",.", title=dict(y=0.98, yanchor="top"),
        showlegend=legenda,
        legend=dict(orientation="h", yanchor="top", y=-0.12, x=0, title_text=""))
    fig.update_xaxes(showgrid=False, title_text="")
    fig.update_yaxes(gridcolor="#ececec", zeroline=True, zerolinecolor="#bdbdbd")
    return fig


def formatar(valor, coluna):
    if valor is None or pd.isna(valor):
        return "—"
    fmt = next(f for c, f in R.METRICAS.values() if c == coluna)
    return fmt.format(valor).replace(",", "X").replace(".", ",").replace("X", ".")


def formato_eixo(coluna):
    return ",.2f" if coluna in R.METRICAS_SALARIO else ",.1f" if coluna in (
        "rotatividade", "pct_a_pedido") else ",.0f"


# ------------------------------------------------------------------- dados
fato, dims, origem = dados.carregar_base()
# Corrige um erro de grafia que vem do layout oficial do MTE
fato["setor"] = fato["setor"].cat.rename_categories(
    lambda s: s.replace("AqÜIcultura", "Aquicultura"))

st.title("Equidade no Emprego Formal")
st.caption(
    "Admissões, desligamentos e salários do mercado formal brasileiro, com cruzamento "
    "de **sexo × raça/cor** · Fonte: Microdados do Novo CAGED (PDET/MTE) · "
    "Tema 08, Big Data e Analytics · ODS 5 e ODS 18")
if origem != "banco":
    st.warning(
        "O banco de dados na Aiven não respondeu. O painel está exibindo a cópia da base "
        f"tratada que fica no repositório (`data/processed`). Origem: {origem}.", icon="⚠️")

# ----------------------------------------------------------------- filtros
meses = list(fato["mes"].cat.categories)
comp_por_mes = dict(zip(fato.drop_duplicates("mes")["mes"], fato.drop_duplicates("mes")["competencia"]))

with st.sidebar:
    st.header("Filtros")
    if len(meses) > 1:
        mes_ini, mes_fim = st.select_slider("Período (mês/ano)", options=meses,
                                            value=(meses[0], meses[-1]))
    else:
        mes_ini = mes_fim = meses[0]
        st.markdown(f"**Período:** {meses[0]}")
    regioes = st.multiselect("Região", sorted(fato["regiao"].dropna().unique()),
                             placeholder="Todas")
    ufs_disp = sorted(fato.loc[fato["regiao"].isin(regioes) if regioes else slice(None), "uf"]
                      .dropna().unique())
    ufs = st.multiselect("Estado (UF)", ufs_disp, placeholder="Todos")
    setores = st.multiselect("Setor econômico (CNAE)", sorted(fato["setor"].dropna().unique()),
                             placeholder="Todos")
    sexos = st.multiselect("Sexo", list(fato["sexo"].cat.categories), placeholder="Todos")
    racas = st.multiselect("Raça/Cor", list(fato["raca_cor"].cat.categories), placeholder="Todas")
    faixas = st.multiselect("Faixa etária", list(fato["faixa_etaria"].cat.categories),
                            placeholder="Todas")
    st.divider()
    fonte_salario = st.radio(
        "Salários considerados", ["Admissão", "Desligamento", "Todos"], horizontal=True,
        help="Padrão do boletim do MTE: salário de admissão.")
    incluir_ni = st.toggle("Mostrar 'não informado' nos gráficos", value=False)
    st.divider()
    st.caption(f"Dados: {'PostgreSQL (Aiven)' if origem == 'banco' else 'arquivo local'} · "
               f"{len(fato):,} linhas na fato agregada".replace(",", "."))

c_ini, c_fim = comp_por_mes[mes_ini], comp_por_mes[mes_fim]
mascara_geo = fato["competencia"].between(c_ini, c_fim)
if regioes:
    mascara_geo &= fato["regiao"].isin(regioes)
if ufs:
    mascara_geo &= fato["uf"].isin(ufs)
if setores:
    mascara_geo &= fato["setor"].isin(setores)
if faixas:
    mascara_geo &= fato["faixa_etaria"].isin(faixas)
mascara = mascara_geo.copy()
if sexos:
    mascara &= fato["sexo"].isin(sexos)
if racas:
    mascara &= fato["raca_cor"].isin(racas)

base_perfil = R.preparar_salarios(fato[mascara_geo], fonte_salario)  # sem filtro de sexo/raça
base_perfil["grupo"] = R.grupo_interseccional(base_perfil["sexo"], base_perfil["raca_cor"])
base = base_perfil[mascara[mascara_geo].values]

if base.empty:
    st.info("Nenhum registro para os filtros escolhidos.")
    st.stop()

# -------------------------------------------------------------------- KPIs
total = R.calcular(base).iloc[0]
por_grupo = R.calcular(base_perfil, ["grupo"])
dif_medio = R.diferenca(por_grupo, "grupo", "salario_medio").get("Mulher negra", np.nan)
dif_hora = R.diferenca(por_grupo, "grupo", "salario_hora_mediano").get("Mulher negra", np.nan)
part_mn = R.participacao(por_grupo, "grupo", "Mulher negra")

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Saldo de empregos", formatar(total["saldo"], "saldo"),
          help="R2: admissões − desligamentos no recorte filtrado.")
k2.metric("Rotatividade", formatar(total["rotatividade"], "rotatividade"),
          help="R3: desligamentos por 100 admissões. Acima de 100, o recorte perdeu vagas.")
k3.metric("Mulheres negras %", formatar(part_mn, "pct_a_pedido"),
          help="R8: admissões de mulheres pretas e pardas ÷ total de admissões.")
k4.metric("Diferença no salário médio", formatar(dif_medio, "pct_a_pedido"),
          help="R7: salário médio da mulher negra em relação ao do homem branco.")
k5.metric("Diferença no salário-hora", formatar(dif_hora, "pct_a_pedido"),
          help="R6/R7: salário-hora mediano da mulher negra em relação ao do homem branco.")
st.caption("Os indicadores de diferença salarial e de participação comparam grupos de sexo × raça/cor e, por "
           "isso, ignoram os filtros de Sexo e Raça/Cor. Os demais filtros valem para tudo.")

aba1, aba2, aba3, aba4 = st.tabs(
    ["Visão interseccional", "Detalhamento por região e setor", "Tabela de dados",
     "Regras de negócio e LGPD"])

# ------------------------------------------------------ 1. visão interseccional
with aba1:
    rotulo = st.radio("Métrica analisada", list(R.METRICAS), horizontal=True, key="metrica1")
    col = R.METRICAS[rotulo][0]

    def sem_ni(df, *colunas):
        if incluir_ni:
            return df
        for c in colunas:
            df = df[~df[c].astype(str).isin(NAO_INFORMADO)]
        return df

    esq, dir_ = st.columns([3, 2])
    with esq:
        t = sem_ni(R.calcular(base, ["raca_cor", "sexo"]), "raca_cor", "sexo")
        fig = px.bar(t, x="raca_cor", y=col, color="sexo", barmode="group",
                     color_discrete_map=CORES_SEXO, title=f"{rotulo} por raça/cor e sexo",
                     hover_data={"admissoes": ":,", "qtd_sal": ":,"},
                     labels={"raca_cor": "Raça/cor", "sexo": "Sexo", col: rotulo,
                             "admissoes": "Admissões", "qtd_sal": "Salários válidos"})
        fig.update_yaxes(tickformat=formato_eixo(col))
        st.plotly_chart(estilo(fig), width="stretch", config=CONFIG_GRAFICO)
    with dir_:
        t = R.calcular(base, ["grupo"])
        t = t[t["grupo"].isin(R.GRUPOS)].copy()
        t["grupo"] = pd.Categorical(t["grupo"].astype(str), R.GRUPOS)
        t = t.sort_values("grupo")
        t["diferenca"] = R.diferenca(t, "grupo", col).values
        t["texto"] = [formatar(v, col) + ("" if g == R.GRUPO_REFERENCIA or pd.isna(p)
                                          else f"  ({p:+.1f}%)".replace(".", ","))
                      for v, g, p in zip(t[col], t["grupo"], t["diferenca"])]
        fig = px.bar(t, y="grupo", x=col, color="grupo", orientation="h", text="texto",
                     color_discrete_map=CORES_GRUPO,
                     title=f"Grupos interseccionais (diferença em relação ao {R.GRUPO_REFERENCIA})",
                     labels={"grupo": "", col: rotulo})
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_yaxes(categoryorder="array", categoryarray=R.GRUPOS[::-1])
        maximo = t[col].abs().max()
        if pd.notna(maximo) and (t[col] >= 0).all():
            fig.update_xaxes(range=[0, maximo * 1.55])
        fig.update_xaxes(tickformat=formato_eixo(col))
        st.plotly_chart(estilo(fig, legenda=False), width="stretch", config=CONFIG_GRAFICO)

    comparar = st.radio("Evolução mensal: comparar por",
                        ["Grupo interseccional", "Sexo", "Raça/Cor"], horizontal=True)
    chave, cores = {"Grupo interseccional": ("grupo", CORES_GRUPO),
                    "Sexo": ("sexo", CORES_SEXO), "Raça/Cor": ("raca_cor", CORES_RACA)}[comparar]
    t = sem_ni(R.calcular(base, ["mes", chave]), chave)
    if t["mes"].nunique() > 1:
        fig = px.line(t, x="mes", y=col, color=chave, markers=True, color_discrete_map=cores,
                      category_orders={"grupo": R.GRUPOS, "sexo": list(CORES_SEXO),
                                       "raca_cor": list(CORES_RACA)},
                      title=f"{rotulo}: evolução mensal por {comparar.lower()}",
                      labels={"mes": "Mês", col: rotulo, chave: comparar})
        fig.update_traces(line_width=2, marker_size=8)
        fig.update_layout(hovermode="x unified")
        fig.update_yaxes(tickformat=formato_eixo(col))
        st.plotly_chart(estilo(fig), width="stretch", config=CONFIG_GRAFICO)
    else:
        st.info("A evolução mensal aparece quando o período tem mais de um mês.")

    t = R.calcular(base, ["faixa_etaria", "grupo"])
    t = t[t["grupo"].isin(R.GRUPOS)]
    if not incluir_ni:
        t = t[~t["faixa_etaria"].astype(str).isin(NAO_INFORMADO)]
    matriz = t.pivot(index="grupo", columns="faixa_etaria", values=col).reindex(R.GRUPOS)
    divergente = col == "saldo"
    fig = px.imshow(matriz, text_auto=formato_eixo(col).replace(",", ""), aspect="auto",
                    color_continuous_scale="RdBu" if divergente else "Blues",
                    color_continuous_midpoint=0 if divergente else None,
                    title=f"{rotulo}: faixa etária × grupo interseccional",
                    labels=dict(x="Faixa etária", y="", color=rotulo))
    st.plotly_chart(estilo(fig, altura=330, legenda=False), width="stretch", config=CONFIG_GRAFICO)

# ---------------------------------------------------------- 2. detalhamento
with aba2:
    st.markdown("Escolha um nível para detalhar: **Brasil → Região → Estado → Setor**. "
                "Na **Bahia**, o detalhamento desce até **município** e **ocupação (CBO)**.")
    rotulo2 = st.radio("Métrica analisada", list(R.METRICAS), horizontal=True, key="metrica2")
    col2 = R.METRICAS[rotulo2][0]

    a, b, c = st.columns(3)
    reg = a.selectbox("Região", ["Todas"] + sorted(base["regiao"].dropna().unique()))
    nivel_base = base if reg == "Todas" else base[base["regiao"] == reg]
    uf = b.selectbox("Estado (UF)", ["Todos"] + sorted(nivel_base["uf"].dropna().unique()),
                     disabled=reg == "Todas")
    if reg != "Todas" and uf != "Todos":
        nivel_base = nivel_base[nivel_base["uf"] == uf]
    setor = c.selectbox("Setor", ["Todos"] + sorted(nivel_base["setor"].dropna().unique()),
                        disabled=uf == "Todos")

    if reg == "Todas":
        filho, titulo = "regiao", "Regiões"
    elif uf == "Todos":
        filho, titulo = "uf", f"Estados da região {reg}"
    else:
        filho, titulo = "setor", f"Setores econômicos de {uf}"
    caminho = " › ".join(["Brasil"] + [x for x in (reg, uf, setor) if x not in ("Todas", "Todos")])
    st.markdown(f"**Você está em:** {caminho}")

    if setor != "Todos":
        nivel_base = nivel_base[nivel_base["setor"] == setor]
    t = R.calcular(nivel_base, [filho, "grupo"])
    t = t[t["grupo"].isin(R.GRUPOS)]
    if filho != "setor" or setor == "Todos":
        horizontal = filho == "setor"
        fig = px.bar(t, x=col2 if horizontal else filho, y=filho if horizontal else col2,
                     color="grupo", barmode="group", orientation="h" if horizontal else "v",
                     color_discrete_map=CORES_GRUPO, category_orders={"grupo": R.GRUPOS},
                     title=f"{rotulo2}: {titulo}", labels={filho: "", col2: rotulo2, "grupo": ""})
        if horizontal:
            fig.update_xaxes(tickformat=formato_eixo(col2))
        else:
            fig.update_yaxes(tickformat=formato_eixo(col2))
        altura = max(400, 70 * t[filho].nunique()) if horizontal else 400
        st.plotly_chart(estilo(fig, altura=altura), width="stretch", config=CONFIG_GRAFICO)
    else:
        t2 = R.calcular(nivel_base, ["grupo"])
        t2 = t2[t2["grupo"].isin(R.GRUPOS)]
        fig = px.bar(t2, x="grupo", y=col2, color="grupo", color_discrete_map=CORES_GRUPO,
                     category_orders={"grupo": R.GRUPOS},
                     title=f"{rotulo2}: {setor} em {uf}", labels={"grupo": "", col2: rotulo2})
        st.plotly_chart(estilo(fig, legenda=False), width="stretch", config=CONFIG_GRAFICO)

    if uf == "BA":
        st.subheader("Bahia em detalhe (base linha a linha)")
        st.caption("Medianas exatas, calculadas sobre cada movimentação. Recortes com menos de "
                   f"{R.MIN_REGISTROS} salários válidos não exibem salário (LGPD).")

        def codigos(dim, chave, coluna, escolhidos):
            d = dims[dim]
            if not escolhidos:
                return tuple(sorted(d[chave].tolist(), key=str))
            return tuple(d.loc[d[coluna].isin(escolhidos), chave].tolist())

        filtros_ba = dict(
            comp_ini=int(c_ini), comp_fim=int(c_fim),
            sexos=tuple(int(x) for x in codigos("dim_sexo", "cod_sexo", "descricao", sexos)),
            racas=tuple(int(x) for x in codigos("dim_raca_cor", "cod_raca_cor", "descricao", racas)),
            faixas=tuple(int(x) for x in codigos("dim_faixa_etaria", "id_faixa_etaria",
                                                 "descricao", faixas)),
            secoes=tuple(str(x) for x in codigos(
                "dim_secao", "cod_secao", "descricao",
                [setor] if setor != "Todos" else setores)),
            fonte_salario=fonte_salario)
        orig = "banco" if origem == "banco" else "arquivo"

        x, y, z = st.columns([2, 2, 1])
        nivel_ba = x.radio("Detalhar por", ["Município", "Ocupação (CBO)"], horizontal=True)
        municipios = dados.detalhe_ba(orig, "Município", **filtros_ba)
        mun = y.selectbox("Município (opcional)",
                          ["Todos"] + municipios.sort_values("admissoes", ascending=False)
                          ["rotulo"].tolist())
        top = z.number_input("Mostrar os", 5, 50, 15, step=5)
        mun_sel = None if mun == "Todos" else mun
        if nivel_ba == "Município" and not mun_sel:
            det = municipios
        else:
            det = dados.detalhe_ba(orig, "Ocupação (CBO)" if nivel_ba != "Município" or mun_sel
                                   else nivel_ba, **filtros_ba, municipio=mun_sel)
        det = det.dropna(subset=[col2]).sort_values("admissoes", ascending=False).head(int(top))
        det = det.sort_values(col2)
        local = mun_sel or "a Bahia"
        quem = "municípios" if nivel_ba == "Município" and not mun_sel else "ocupações"
        fig = px.bar(det, x=col2, y="rotulo", orientation="h",
                     title=f"{rotulo2}: {quem} com mais admissões {'em ' + local if mun_sel else 'n' + local}",
                     hover_data={"admissoes": ":,", "desligamentos": ":,", "qtd_sal": ":,"},
                     labels={"rotulo": "", col2: rotulo2, "admissoes": "Admissões",
                             "desligamentos": "Desligamentos", "qtd_sal": "Salários válidos"})
        fig.update_traces(marker_color="#257de0")
        fig.update_xaxes(tickformat=formato_eixo(col2))
        st.plotly_chart(estilo(fig, altura=max(380, 28 * len(det)), legenda=False),
                        width="stretch", config=CONFIG_GRAFICO)

        g = dados.detalhe_ba(orig, "Grupo interseccional", **filtros_ba, municipio=mun_sel)
        g = g[g["rotulo"].isin(R.GRUPOS)]
        fig = px.bar(g, x="rotulo", y=col2, color="rotulo", color_discrete_map=CORES_GRUPO,
                     category_orders={"rotulo": R.GRUPOS},
                     title=f"{rotulo2} por grupo interseccional {'em ' + local if mun_sel else 'n' + local}",
                     labels={"rotulo": "", col2: rotulo2})
        fig.update_yaxes(tickformat=formato_eixo(col2))
        st.plotly_chart(estilo(fig, altura=340, legenda=False), width="stretch", config=CONFIG_GRAFICO)
    elif reg == "Nordeste" or reg == "Todas":
        st.caption("Selecione Nordeste › BA para descer até município e ocupação.")

# ------------------------------------------------------------ 3. tabela
with aba3:
    opcoes = {"Mês": "mes", "Região": "regiao", "UF": "uf", "Setor": "setor", "Sexo": "sexo",
              "Raça/Cor": "raca_cor", "Grupo interseccional": "grupo",
              "Faixa etária": "faixa_etaria"}
    escolha = st.multiselect("Agrupar por", list(opcoes), default=["Sexo", "Raça/Cor"])
    chaves = [opcoes[e] for e in escolha]
    t = R.calcular(base, chaves) if chaves else R.calcular(base)
    exibir = {**{opcoes[e]: e for e in escolha}, "admissoes": "Admissões",
              "desligamentos": "Desligamentos", "saldo": "Saldo",
              "rotatividade": "Rotatividade", "pct_a_pedido": "Deslig. a pedido (%)",
              "qtd_sal": "Salários válidos", "salario_medio": "Salário médio",
              "salario_mediano": "Salário mediano", "salario_hora_mediano": "Salário-hora mediano"}
    t = t[[c for c in exibir if c in t.columns]].rename(columns=exibir)
    st.dataframe(t, width="stretch", hide_index=True,
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                                ["Rotatividade", "Deslig. a pedido (%)", "Salário médio",
                                 "Salário mediano", "Salário-hora mediano"]})
    st.download_button("Baixar CSV", t.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       "caged_equidade_recorte.csv", "text/csv")

# ------------------------------------------------------------ 4. regras
with aba4:
    st.markdown(f"""
**Regras de negócio aplicadas no painel** (código em `dashboard/regras.py`)

| Regra | Definição |
|---|---|
| R1 Grupos interseccionais | Negra(o) = raça/cor **Preta + Parda** (critério do IBGE). Grupos: Homem branco, Mulher branca, Homem negro, Mulher negra |
| R2 Saldo | Admissões − desligamentos |
| R3 Rotatividade (aproximação) | Desligamentos ÷ admissões × 100. A taxa oficial de rotatividade usa o estoque de vínculos da RAIS, que o CAGED não tem |
| R4 Desligamento a pedido | Desligamentos a pedido (tipo 40) ÷ desligamentos × 100 |
| R5 Salário médio | Σ soma dos salários ÷ Σ quantidade de salários válidos (exato em qualquer recorte) |
| R6 Medianas | Mediana ponderada das medianas da fato agregada (peso = salários válidos). Na Bahia, mediana exata |
| R7 Diferença salarial | (valor do grupo ÷ valor do Homem branco − 1) × 100 |
| R8 Participação | Admissões do grupo ÷ admissões totais × 100 |
| R9 Supressão LGPD | Salário só é exibido quando o recorte tem pelo menos {R.MIN_REGISTROS} salários válidos |
| R10 Fonte do salário | Admissão (padrão do MTE), desligamento ou ambos |

**Qualidade dos dados (aplicada no tratamento):** salário válido só se for mensal e estiver entre 0,3 e 150
salários mínimos; declarações fora do prazo (FOR) somadas e exclusões (EXC) descontadas na competência
correta; o saldo de agosto/2026 bate com o número oficial do MTE (+165.827).

**LGPD:** os microdados do CAGED já são publicados sem identificação (sem nome, CPF, PIS ou CNPJ);
a idade exata foi trocada por faixa etária; nenhum recorte com menos de {R.MIN_REGISTROS} salários
exibe valores de salário.
""")
