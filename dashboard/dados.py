"""Acesso aos dados do painel.

Fonte principal: PostgreSQL na Aiven (DATABASE_URL nos Secrets do Streamlit
Cloud ou no .env local). Se o banco não responder (por exemplo, serviço
gratuito desligado), o painel usa a cópia da base tratada que fica em
data/processed/ no próprio repositório e avisa na tela.

Nenhuma credencial fica no código.
"""
from pathlib import Path
import os

import numpy as np
import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
DIR_PROCESSADO = RAIZ / "data" / "processed"

COLUNAS_FATO = [
    "competencia", "cod_uf", "cod_secao", "cod_sexo", "cod_raca_cor",
    "id_faixa_etaria", "cod_tipo_mov", "qtd_admissoes", "qtd_desligamentos",
    "saldo", "qtd_salario_valido", "soma_salario", "mediana_salario",
    "mediana_salario_hora",
]
DIMENSOES = ["dim_tempo", "dim_regiao", "dim_uf", "dim_secao", "dim_sexo",
             "dim_raca_cor", "dim_faixa_etaria", "dim_tipo_movimentacao"]
TEXTO = {"cod_secao": str, "cod_municipio": str, "cod_cbo": str}


# ----------------------------------------------------------------- conexão
def url_banco() -> str | None:
    try:
        if "DATABASE_URL" in st.secrets:
            return st.secrets["DATABASE_URL"]
    except Exception:  # sem secrets.toml
        pass
    try:
        from dotenv import load_dotenv
        load_dotenv(RAIZ / ".env")
    except ImportError:
        pass
    return os.getenv("DATABASE_URL")


def _consultar(sql: str, params=None) -> pd.DataFrame:
    import psycopg2
    with psycopg2.connect(url_banco(), connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            colunas = [c.name for c in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=colunas)


# ------------------------------------------------------- carga da fato Brasil
def _arquivo_mais_recente(prefixo: str) -> Path:
    """Escolhe o CSV tratado que cobre mais meses (nome: prefixo_AAAAMM_AAAAMM.csv.gz)."""
    arquivos = sorted(DIR_PROCESSADO.glob(f"{prefixo}_*.csv.gz"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum {prefixo} em {DIR_PROCESSADO}")

    def chave(p: Path):
        ini, fim = p.name.replace(".csv.gz", "").split("_")[-2:]
        return (int(fim), int(fim) - int(ini))
    return max(arquivos, key=chave)


@st.cache_data(ttl=3600, show_spinner="Carregando a base do banco de dados...")
def carregar_base() -> tuple[pd.DataFrame, dict, str]:
    """Devolve (fato agregada com descrições, dimensões, origem dos dados)."""
    origem = "banco"
    try:
        if not url_banco():
            raise RuntimeError("DATABASE_URL não configurada")
        fato = _consultar(
            f"SELECT {', '.join(COLUNAS_FATO)} FROM fato_movimentacao_agregada")
        dims = {d: _consultar(f"SELECT * FROM {d}") for d in DIMENSOES}
    except Exception as erro:  # banco fora do ar: usa a cópia do repositório
        origem = f"arquivo ({type(erro).__name__})"
        fato = pd.read_csv(_arquivo_mais_recente("fato_movimentacao_agregada"), dtype=TEXTO)
        dims = {d: pd.read_csv(DIR_PROCESSADO / "dimensoes" / f"{d}.csv", dtype=TEXTO)
                for d in DIMENSOES}
    return _enriquecer(fato, dims), dims, origem


def _rotulos_mes(dim_tempo: pd.DataFrame) -> dict:
    nomes = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    return {int(r.competencia): f"{nomes[int(r.mes) - 1]}/{int(r.ano)}"
            for r in dim_tempo.itertuples()}


def _enriquecer(fato: pd.DataFrame, dims: dict) -> pd.DataFrame:
    """Troca códigos por descrições (categorias, para economizar memória)."""
    for c in ["soma_salario", "mediana_salario", "mediana_salario_hora"]:
        fato[c] = pd.to_numeric(fato[c], errors="coerce").astype(float)
    for c in ["competencia", "cod_uf", "cod_sexo", "cod_raca_cor", "id_faixa_etaria",
              "cod_tipo_mov", "qtd_admissoes", "qtd_desligamentos", "saldo",
              "qtd_salario_valido"]:
        fato[c] = pd.to_numeric(fato[c]).astype("int64")

    uf = dims["dim_uf"].astype({"cod_uf": int, "cod_regiao": int}).merge(
        dims["dim_regiao"].astype({"cod_regiao": int}).rename(columns={"nome": "regiao"}),
        on="cod_regiao")

    def mapa(dim, chave, valor):
        d = dims[dim]
        return dict(zip(d[chave].astype(type(fato[chave].iloc[0])), d[valor]))

    def categoria(serie, ordem=None):
        return pd.Categorical(serie, categories=ordem) if ordem else serie.astype("category")

    fato["uf"] = categoria(fato["cod_uf"].map(dict(zip(uf.cod_uf, uf.sigla))))
    fato["regiao"] = categoria(fato["cod_uf"].map(dict(zip(uf.cod_uf, uf.regiao))))
    fato["setor"] = categoria(fato["cod_secao"].map(mapa("dim_secao", "cod_secao", "descricao")))
    fato["sexo"] = categoria(fato["cod_sexo"].map(mapa("dim_sexo", "cod_sexo", "descricao")))
    raca = dims["dim_raca_cor"].astype({"cod_raca_cor": int}).sort_values("cod_raca_cor")
    fato["raca_cor"] = categoria(fato["cod_raca_cor"].map(dict(zip(raca.cod_raca_cor, raca.descricao))),
                                 list(raca.descricao))
    faixa = dims["dim_faixa_etaria"].astype({"id_faixa_etaria": int}).sort_values("id_faixa_etaria")
    fato["faixa_etaria"] = categoria(
        fato["id_faixa_etaria"].map(dict(zip(faixa.id_faixa_etaria, faixa.descricao))),
        list(faixa.descricao))
    fato["classe"] = categoria(fato["cod_tipo_mov"].map(
        mapa("dim_tipo_movimentacao", "cod_tipo_mov", "classe")))
    rotulos = _rotulos_mes(dims["dim_tempo"])
    fato["mes"] = categoria(fato["competencia"].map(rotulos),
                            [rotulos[c] for c in sorted(rotulos)])
    return fato


# --------------------------------------------- detalhe da Bahia (drill-down)
CAMPOS_BA = {
    "Município": ("m.nome", "municipio"),
    "Ocupação (CBO)": ("c.descricao", "ocupacao"),
    "Grupo interseccional": (
        "CASE WHEN f.cod_sexo = 1 AND f.cod_raca_cor = 1 THEN 'Homem branco' "
        "WHEN f.cod_sexo = 3 AND f.cod_raca_cor = 1 THEN 'Mulher branca' "
        "WHEN f.cod_sexo = 1 AND f.cod_raca_cor IN (2, 3) THEN 'Homem negro' "
        "WHEN f.cod_sexo = 3 AND f.cod_raca_cor IN (2, 3) THEN 'Mulher negra' "
        "ELSE 'Outros' END", "grupo"),
}


@st.cache_data(ttl=3600, show_spinner="Consultando o detalhe da Bahia...")
def detalhe_ba(origem: str, nivel: str, comp_ini: int, comp_fim: int, sexos: tuple,
               racas: tuple, faixas: tuple, secoes: tuple, fonte_salario: str,
               municipio: str | None = None) -> pd.DataFrame:
    """Agrega a fato linha a linha da Bahia pelo nível pedido.

    Medianas exatas (percentile_cont), porque aqui há um registro por movimentação.
    Os filtros chegam como códigos.
    """
    if origem == "banco":
        return _detalhe_ba_sql(nivel, comp_ini, comp_fim, sexos, racas, faixas,
                               secoes, fonte_salario, municipio)
    return _detalhe_ba_csv(nivel, comp_ini, comp_fim, sexos, racas, faixas,
                           secoes, fonte_salario, municipio)


def _condicao_salario(fonte: str, alias: str = "f") -> str:
    classe = {"Admissão": f"{alias}.saldo = 1", "Desligamento": f"{alias}.saldo = -1"}
    extra = classe.get(fonte, "TRUE")
    return f"({alias}.fl_salario_valido AND {alias}.peso = 1 AND {extra})"


def _detalhe_ba_sql(nivel, comp_ini, comp_fim, sexos, racas, faixas, secoes,
                    fonte_salario, municipio):
    expr, _ = CAMPOS_BA[nivel]
    ok = _condicao_salario(fonte_salario)
    sql = f"""
        SELECT {expr} AS rotulo,
               SUM(CASE WHEN f.saldo = 1  THEN f.peso ELSE 0 END) AS admissoes,
               SUM(CASE WHEN f.saldo = -1 THEN f.peso ELSE 0 END) AS desligamentos,
               SUM(f.saldo * f.peso) AS saldo,
               SUM(CASE WHEN f.saldo = -1 AND f.cod_tipo_mov = 40 THEN f.peso ELSE 0 END) AS desl_pedido,
               COUNT(*) FILTER (WHERE {ok}) AS qtd_sal,
               AVG(f.salario) FILTER (WHERE {ok})::float8 AS salario_medio,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY f.salario)
                   FILTER (WHERE {ok}) AS salario_mediano,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY f.salario_hora)
                   FILTER (WHERE {ok} AND f.salario_hora IS NOT NULL) AS salario_hora_mediano
        FROM fato_movimentacao_ba f
        JOIN dim_municipio m ON m.cod_municipio = f.cod_municipio
        JOIN dim_cbo c       ON c.cod_cbo       = f.cod_cbo
        WHERE f.competencia BETWEEN %s AND %s
          AND f.cod_sexo = ANY(%s) AND f.cod_raca_cor = ANY(%s)
          AND f.id_faixa_etaria = ANY(%s) AND f.cod_secao = ANY(%s)
          {"AND m.nome = %s" if municipio else ""}
        GROUP BY 1
    """
    params = [comp_ini, comp_fim, list(sexos), list(racas), list(faixas), list(secoes)]
    if municipio:
        params.append(municipio)
    return _finalizar(_consultar(sql, params))


@st.cache_data(show_spinner=False)
def _fato_ba_csv() -> pd.DataFrame:
    df = pd.read_csv(_arquivo_mais_recente("fato_movimentacao_ba"), dtype=TEXTO)
    mun = pd.read_csv(DIR_PROCESSADO / "dimensoes" / "dim_municipio.csv", dtype=TEXTO)
    cbo = pd.read_csv(DIR_PROCESSADO / "dimensoes" / "dim_cbo.csv", dtype=TEXTO)
    df["municipio"] = df["cod_municipio"].map(dict(zip(mun.cod_municipio, mun.nome)))
    df["ocupacao"] = df["cod_cbo"].map(dict(zip(cbo.cod_cbo, cbo.descricao)))
    negra = df["cod_raca_cor"].isin([2, 3])
    df["grupo"] = np.select(
        [(df.cod_sexo == 1) & (df.cod_raca_cor == 1), (df.cod_sexo == 3) & (df.cod_raca_cor == 1),
         (df.cod_sexo == 1) & negra, (df.cod_sexo == 3) & negra],
        ["Homem branco", "Mulher branca", "Homem negro", "Mulher negra"], default="Outros")
    return df


def _detalhe_ba_csv(nivel, comp_ini, comp_fim, sexos, racas, faixas, secoes,
                    fonte_salario, municipio):
    df = _fato_ba_csv()
    df = df[df.competencia.between(comp_ini, comp_fim) & df.cod_sexo.isin(sexos)
            & df.cod_raca_cor.isin(racas) & df.id_faixa_etaria.isin(faixas)
            & df.cod_secao.isin(secoes)]
    if municipio:
        df = df[df.municipio == municipio]
    col = CAMPOS_BA[nivel][1]
    ok = df.fl_salario_valido & (df.peso == 1)
    if fonte_salario == "Admissão":
        ok &= df.saldo == 1
    elif fonte_salario == "Desligamento":
        ok &= df.saldo == -1
    d = df.assign(
        adm=np.where(df.saldo == 1, df.peso, 0), desl=np.where(df.saldo == -1, df.peso, 0),
        sp=df.saldo * df.peso,
        dp=np.where((df.saldo == -1) & (df.cod_tipo_mov == 40), df.peso, 0),
        ok=ok, sal=df.salario.where(ok), salh=df.salario_hora.where(ok))
    r = d.groupby(col).agg(admissoes=("adm", "sum"), desligamentos=("desl", "sum"),
                           saldo=("sp", "sum"), desl_pedido=("dp", "sum"),
                           qtd_sal=("ok", "sum"), salario_medio=("sal", "mean"),
                           salario_mediano=("sal", "median"),
                           salario_hora_mediano=("salh", "median"))
    return _finalizar(r.reset_index().rename(columns={col: "rotulo"}))


def _finalizar(df: pd.DataFrame) -> pd.DataFrame:
    """Aplica as regras R3, R4 e R9 ao resultado do detalhe."""
    from regras import MIN_REGISTROS, METRICAS_SALARIO
    for c in df.columns.drop("rotulo"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    df["rotatividade"] = df.desligamentos / df.admissoes.replace(0, np.nan) * 100
    df["pct_a_pedido"] = df.desl_pedido / df.desligamentos.replace(0, np.nan) * 100
    df.loc[df.qtd_sal < MIN_REGISTROS, list(METRICAS_SALARIO)] = np.nan
    return df
