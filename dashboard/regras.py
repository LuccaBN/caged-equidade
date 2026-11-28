"""Regras de negócio do painel.

Todas as fórmulas que transformam a base tratada em indicadores ficam aqui,
separadas da interface. Cada função recebe a fato agregada (já com as
descrições das dimensões) e devolve números prontos para exibir.

Resumo das regras (detalhadas no README, seção "Regras de negócio"):

R1  Grupos interseccionais: "negra(o)" = raça/cor Preta + Parda (critério do IBGE).
    Os quatro grupos de comparação são Homem branco, Mulher branca,
    Homem negro e Mulher negra.
R2  Saldo = admissões − desligamentos.
R3  Rotatividade (aproximação com o CAGED) = desligamentos ÷ admissões × 100.
    Acima de 100, o grupo perdeu mais vagas do que ganhou.
R4  Desligamento a pedido (%) = desligamentos a pedido (tipo 40) ÷ desligamentos × 100.
R5  Salário médio = Σ soma_salario ÷ Σ qtd_salario_valido (média exata em qualquer recorte).
R6  Salário mediano e salário-hora mediano = mediana ponderada das medianas dos
    grupos da fato agregada, com peso = qtd_salario_valido (aproximação, porque a
    mediana não pode ser recomposta exatamente depois de agregada).
R7  Diferença salarial (%) = (valor do grupo ÷ valor do Homem branco − 1) × 100.
R8  Participação nas admissões (%) = admissões do grupo ÷ admissões totais × 100.
R9  LGPD: indicadores de salário só aparecem quando o recorte tem pelo menos
    5 salários válidos (MIN_REGISTROS).
R10 Os salários usados podem ser os de admissão (padrão, como no boletim do MTE),
    os de desligamento ou ambos.
"""
import numpy as np
import pandas as pd

MIN_REGISTROS = 5
COD_DESLIGAMENTO_A_PEDIDO = 40
RACAS_NEGRAS = ("Preta", "Parda")

GRUPO_REFERENCIA = "Homem branco"
GRUPOS = ["Homem branco", "Mulher branca", "Homem negro", "Mulher negra"]

# Métricas que o usuário pode escolher no painel: rótulo -> (coluna, formato)
METRICAS = {
    "Salário médio (R$)": ("salario_medio", "R$ {:,.2f}"),
    "Salário mediano (R$)": ("salario_mediano", "R$ {:,.2f}"),
    "Salário-hora mediano (R$)": ("salario_hora_mediano", "R$ {:,.2f}"),
    "Rotatividade (deslig. por 100 admissões)": ("rotatividade", "{:,.1f}"),
    "Desligamento a pedido (%)": ("pct_a_pedido", "{:,.1f}%"),
    "Saldo de empregos": ("saldo", "{:,.0f}"),
    "Admissões": ("admissoes", "{:,.0f}"),
}
METRICAS_SALARIO = {"salario_medio", "salario_mediano", "salario_hora_mediano"}


def grupo_interseccional(sexo: pd.Series, raca: pd.Series) -> pd.Series:
    """R1: Homem/Mulher × branca(o)/negra(o). Demais combinações ficam como 'Outros'."""
    cor = np.select(
        [raca.isin(RACAS_NEGRAS), raca.eq("Branca")], ["negra", "branca"], default="")
    resultado = np.select(
        [(sexo == "Homem") & (cor == "branca"), (sexo == "Mulher") & (cor == "branca"),
         (sexo == "Homem") & (cor == "negra"), (sexo == "Mulher") & (cor == "negra")],
        GRUPOS, default="Outros")
    return pd.Series(resultado, index=sexo.index, dtype="category")


def preparar_salarios(df: pd.DataFrame, fonte: str) -> pd.DataFrame:
    """R10: mantém os campos de salário só nas linhas da classe escolhida.

    fonte: 'Admissão', 'Desligamento' ou 'Todos'.
    """
    df = df.copy()
    if fonte == "Todos":
        usar = df["classe"].isin(["Admissão", "Desligamento"])
    else:
        usar = df["classe"].eq(fonte)
    df["qtd_sal"] = df["qtd_salario_valido"].where(usar, 0)
    df["soma_sal"] = df["soma_salario"].where(usar, 0.0)
    df["med_sal"] = df["mediana_salario"].where(usar)
    df["med_sal_hora"] = df["mediana_salario_hora"].where(usar)
    df["desl_pedido"] = df["qtd_desligamentos"].where(
        df["cod_tipo_mov"].eq(COD_DESLIGAMENTO_A_PEDIDO), 0)
    return df


def _mediana_ponderada(df: pd.DataFrame, chaves: list, valor: str, peso: str) -> pd.Series:
    """R6: mediana ponderada por grupo (vetorizada)."""
    d = df.loc[df[valor].notna() & (df[peso] > 0), chaves + [valor, peso]]
    if d.empty:
        return pd.Series(dtype=float)
    d = d.sort_values(chaves + [valor]) if chaves else d.sort_values(valor)
    if chaves:
        acumulado = d.groupby(chaves, observed=True)[peso].cumsum()
        total = d.groupby(chaves, observed=True)[peso].transform("sum")
    else:
        acumulado = d[peso].cumsum()
        total = pd.Series(d[peso].sum(), index=d.index)
    d = d[acumulado >= total / 2]
    if chaves:
        return d.groupby(chaves, observed=True)[valor].first()
    return pd.Series([d[valor].iloc[0]])


def calcular(df: pd.DataFrame, chaves: list | None = None) -> pd.DataFrame:
    """Calcula todos os indicadores (R2 a R6 e R9) para o agrupamento pedido.

    df precisa ter passado por preparar_salarios().
    """
    chaves = list(chaves or [])
    if chaves:
        g = df.groupby(chaves, observed=True)
        base = g.agg(admissoes=("qtd_admissoes", "sum"),
                     desligamentos=("qtd_desligamentos", "sum"),
                     saldo=("saldo", "sum"),
                     desl_pedido=("desl_pedido", "sum"),
                     qtd_sal=("qtd_sal", "sum"),
                     soma_sal=("soma_sal", "sum"))
    else:
        base = pd.DataFrame({
            "admissoes": [df["qtd_admissoes"].sum()],
            "desligamentos": [df["qtd_desligamentos"].sum()],
            "saldo": [df["saldo"].sum()],
            "desl_pedido": [df["desl_pedido"].sum()],
            "qtd_sal": [df["qtd_sal"].sum()],
            "soma_sal": [df["soma_sal"].sum()],
        })

    base["rotatividade"] = base["desligamentos"] / base["admissoes"].replace(0, np.nan) * 100
    base["pct_a_pedido"] = base["desl_pedido"] / base["desligamentos"].replace(0, np.nan) * 100
    base["salario_medio"] = base["soma_sal"] / base["qtd_sal"].replace(0, np.nan)
    base["salario_mediano"] = _mediana_ponderada(df, chaves, "med_sal", "qtd_sal")
    base["salario_hora_mediano"] = _mediana_ponderada(df, chaves, "med_sal_hora", "qtd_sal")
    # R9: supressão LGPD
    poucos = base["qtd_sal"] < MIN_REGISTROS
    base.loc[poucos, list(METRICAS_SALARIO)] = np.nan
    return base.reset_index() if chaves else base


def diferenca(tabela: pd.DataFrame, coluna_grupo: str, metrica: str,
        referencia: str = GRUPO_REFERENCIA) -> pd.Series:
    """R7: diferença percentual de cada grupo em relação à referência."""
    t = tabela.set_index(coluna_grupo)[metrica]
    if referencia not in t.index or pd.isna(t[referencia]) or t[referencia] == 0:
        return pd.Series(np.nan, index=t.index)
    return (t / t[referencia] - 1) * 100


def participacao(tabela: pd.DataFrame, coluna_grupo: str, grupo: str) -> float:
    """R8: participação do grupo no total de admissões."""
    total = tabela["admissoes"].sum()
    if total == 0:
        return np.nan
    return tabela.loc[tabela[coluna_grupo] == grupo, "admissoes"].sum() / total * 100
