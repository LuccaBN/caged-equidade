# Equidade no Emprego Formal: Novo CAGED

Projeto prático da disciplina **Big Data e Analytics**.
**Tema 08:** Dinâmica de Emprego Formal e Turnover Setorial (ODS 5 e ODS 18).
**Equipe:** Lucca Barbosa Nygaard e Guilherme de Jesus Duque Teixeira.

O projeto analisa admissões, desligamentos e salários do mercado formal brasileiro,
cruzando **sexo e raça/cor**, a partir dos microdados públicos do Novo CAGED.

**Painel online:** https://caged-equidade.streamlit.app
**Período carregado:** março a agosto de 2026 (6 competências)

| Etapa do guia | Onde está |
|---|---|
| 1. Negócio & LGPD | Seções [LGPD](#lgpd) e [7. Os 5 V's](#7-os-5-vs-aplicados-ao-novo-caged) |
| 2. Ingestão & Tipagem | `etl/extract.py`, seção [8. Tipos de dados](#8-classificação-dos-tipos-de-dados) |
| 3. ETL & Tratamento | `etl/transform.py`, seção 2 e [docs/DECISOES.md](docs/DECISOES.md) |
| 4. Modelagem BD | `sql/schema.sql`, seções 4 e [9. Escolha do banco](#9-escolha-do-banco-relacional-vs-não-relacional) |
| 5. Regras de Negócio | `dashboard/regras.py`, seção [10. Regras de negócio](#10-regras-de-negócio-e-métricas-interseccionais) |
| 6. Painel Dinâmico | `dashboard/app.py`, seção [11. Painel](#11-painel-dinâmico) |

---

## Estrutura do repositório

```
caged-equidade/
├── etl/                      Processo de tratamento (Python)
│   ├── config.py             Parâmetros e regras (todas as decisões em um lugar)
│   ├── extract.py            Download do FTP do MTE e descompactação
│   ├── transform.py          Limpeza, tipagem, regras de qualidade e agregação
│   ├── dimensoes.py          Tabelas de dimensão a partir do layout do MTE
│   ├── load.py               Criação do esquema e carga no PostgreSQL
│   └── pipeline.py           Orquestra tudo (ponto de entrada)
├── sql/schema.sql            Estrutura do banco (modelo estrela + visões)
├── terraform/                Provisionamento do PostgreSQL na Aiven
├── dashboard/                Painel interativo (Streamlit)
│   ├── app.py                Interface: filtros, indicadores, gráficos e detalhamento
│   ├── regras.py             Regras de negócio (fórmulas dos indicadores)
│   ├── dados.py              Leitura do banco (com cópia local de reserva)
│   ├── requirements.txt      Dependências do painel (usadas pelo Streamlit Cloud)
│   └── .streamlit/           Tema e modelo de secrets
├── data/
│   ├── amostra_original/     Primeiras 1.000 linhas do arquivo original, sem alteração
│   ├── processed/            Base tratada exportada (CSV)
│   └── raw/                  Arquivos originais baixados (fora do Git)
├── docs/
│   ├── DECISOES.md           Decisões técnicas e justificativas
│   └── relatorios/           Relatório de cada carga (original x tratado)
├── .env.example              Modelo de variáveis de ambiente
└── requirements.txt
```

## Arquitetura

```
 FTP do MTE (PDET)        ETL (Python / Pandas)          Aiven PostgreSQL (gratuito)        Streamlit Cloud
 ┌───────────────┐        ┌────────────────────┐  COPY  ┌──────────────────────────┐  SQL  ┌──────────────────┐
 │ CAGEDMOV .7z  │ ─────► │ extract            │ ─────► │ 11 dimensões             │ ────► │ dashboard/app.py │
 │ CAGEDFOR .7z  │        │ transform          │        │ 2 tabelas fato           │ (SSL) │ indicadores,     │
 │ CAGEDEXC .7z  │        │ load               │        │ visões + controle_carga  │       │ detalhamento     │
 │ Layout .xlsx  │        └─────────┬──────────┘        └──────────────────────────┘       └──────────────────┘
 └───────────────┘                  │ CSV tratado                     ▲                            ▲
                                    ▼                                 │                            │
                             data/processed/ ─────────────── reserva, se o banco cair ─────────────┘
                                                            provisionado via Terraform
   Credenciais: .env (ETL), terraform.tfvars (Terraform) e segredos do Streamlit (painel), todos fora do Git
```

```mermaid
flowchart LR
    A[FTP PDET/MTE<br/>CAGEDMOV, FOR, EXC .7z<br/>Layout .xlsx] -->|extract.py| B[ETL Python/Pandas<br/>blocos de 500 mil linhas]
    B -->|transform.py<br/>limpeza, tipagem, regras| C[(Aiven PostgreSQL<br/>plano gratuito 1 GB<br/>modelo estrela)]
    B -->|CSV tratado| D[data/processed]
    T[Terraform<br/>aiven provider] -->|provisiona| C
    C -->|SQL com SSL| E[Streamlit Cloud<br/>dashboard/app.py]
    D -.->|reserva se o banco cair| E
    S[.env / Secrets] -.-> B
    S -.-> E
```

---

## 1. Origem dos dados (versão original)

| Item | Valor |
|---|---|
| Fonte | Microdados Não Identificados do Novo CAGED, Ministério do Trabalho e Emprego |
| Local | `ftp://ftp.mtps.gov.br/pdet/microdados/NOVO CAGED/<ano>/<AAAAMM>/` |
| Formato | `.7z` contendo `.txt` delimitado por `;`, UTF-8, vírgula decimal |
| Arquivos | `CAGEDMOV` (movimentações), `CAGEDFOR` (fora do prazo), `CAGEDEXC` (exclusões) |
| Dicionário | `Layout Não-identificado Novo Caged Movimentação.xlsx` (22 abas de códigos) |
| Versão utilizada | Competência **agosto/2026** (publicada em setembro/2026) |
| Recorte | Brasil inteiro agregado; **Bahia** linha a linha; janela de 6 meses (março a agosto de 2026) |
| Características | Base não identificada (sem CPF/nome); 4,4 milhões de linhas/mês; códigos numéricos explicados pelo layout; sexo e raça/cor em todas as linhas |

**Arquivos originais processados nesta versão:**

| Arquivo | Linhas | Colunas | Tamanho |
|---|---|---|---|
| CAGEDMOV202608.txt | 4.423.299 | 28 | 465 MB (51 MB compactado) |
| CAGEDFOR202608.txt | 58.024 | 28 | 6,1 MB |
| CAGEDEXC202608.txt | 13.056 | 30 | 1,5 MB |

Um trecho do arquivo original, sem nenhuma alteração, fica em
`data/amostra_original/` para comparação com a versão tratada.

## 2. Processo de tratamento

O processo de tratamento roda com um comando e executa, em ordem:

1. **Extração:** baixa os três arquivos da competência e o layout do FTP e descompacta (`extract.py`).
2. **Leitura em blocos:** lê 500 mil linhas por vez, só com as colunas necessárias (`transform.py`).
3. **Padronização:** renomeia as colunas para `snake_case` sem acento (ex.: `raçacor` vira `cod_raca_cor`).
4. **Tipagem:** converte texto em inteiro, decimal, booleano e código com zeros à esquerda.
5. **Regras de qualidade:** invalida salários anômalos, trata nulos e gera a faixa etária.
6. **Ajustes oficiais:** soma as declarações fora do prazo (FOR) e desconta as exclusões (EXC) na competência a que pertencem.
7. **Agregação:** monta a fato agregada do Brasil e a fato detalhada da Bahia.
8. **Dimensões:** gera as tabelas de códigos a partir do layout do MTE e completa códigos ausentes.
9. **Exportação:** grava a base tratada em `data/processed/` (CSV).
10. **Carga:** cria o esquema e grava no PostgreSQL com `COPY`, de forma idempotente.
11. **Relatório:** salva em `docs/relatorios/` e na tabela `controle_carga` o que foi lido e o que foi gravado.

As decisões e suas justificativas estão em **[docs/DECISOES.md](docs/DECISOES.md)**.

## 3. Versão tratada (resultado)

Resultado da carga de agosto/2026, o mês usado para validar o tratamento contra o número oficial
(`docs/relatorios/relatorio_carga_202608_202608.json`). O relatório da carga dos 6 meses fica em
`docs/relatorios/relatorio_carga_202603_202608.json`.

| Indicador | Valor |
|---|---|
| Linhas lidas dos arquivos originais | 4.494.379 |
| Linhas de FOR/EXC de meses fora da janela (descartadas) | 71.080 |
| Linhas da fato agregada (Brasil) | 85.641 |
| Linhas da fato detalhada (Bahia) | 176.743 |
| Admissões | 2.294.563 |
| Desligamentos | 2.128.736 |
| **Saldo de empregos** | **+165.827** |
| Salários válidos para análise | 4.093.832 (91,1%) |
| Salários zerados | 55.913 |
| Salários não mensais | 335.973 |
| Salários fora da faixa válida | 8.661 |
| Idades nulas | 2.888 |
| Códigos de CBO ausentes no layout | 12 |

**Validação:** o saldo calculado (+165.827) é **idêntico ao saldo oficial** divulgado
pelo MTE para agosto/2026.

**Base tratada exportada** (`data/processed/`):
- `fato_movimentacao_agregada_202608_202608.csv.gz` (1,1 MB)
- `fato_movimentacao_ba_202608_202608.csv.gz` (2,0 MB)
- `dimensoes/*.csv` (11 tabelas)

---

## 4. Modelagem do banco

**Estratégia:** esquema estrela, com duas tabelas fato de granularidades
diferentes ligadas às mesmas dimensões. Justificativa detalhada em
[docs/DECISOES.md](docs/DECISOES.md#modelagem).

```mermaid
erDiagram
    dim_regiao ||--o{ dim_uf : contem
    dim_uf ||--o{ dim_municipio : contem
    dim_tempo ||--o{ fato_movimentacao_agregada : competencia
    dim_uf ||--o{ fato_movimentacao_agregada : cod_uf
    dim_secao ||--o{ fato_movimentacao_agregada : cod_secao
    dim_sexo ||--o{ fato_movimentacao_agregada : cod_sexo
    dim_raca_cor ||--o{ fato_movimentacao_agregada : cod_raca_cor
    dim_faixa_etaria ||--o{ fato_movimentacao_agregada : id_faixa_etaria
    dim_tipo_movimentacao ||--o{ fato_movimentacao_agregada : cod_tipo_mov
    dim_tempo ||--o{ fato_movimentacao_ba : competencia
    dim_municipio ||--o{ fato_movimentacao_ba : cod_municipio
    dim_uf ||--o{ fato_movimentacao_ba : cod_uf
    dim_secao ||--o{ fato_movimentacao_ba : cod_secao
    dim_cbo ||--o{ fato_movimentacao_ba : cod_cbo
    dim_sexo ||--o{ fato_movimentacao_ba : cod_sexo
    dim_raca_cor ||--o{ fato_movimentacao_ba : cod_raca_cor
    dim_faixa_etaria ||--o{ fato_movimentacao_ba : id_faixa_etaria
    dim_instrucao ||--o{ fato_movimentacao_ba : cod_instrucao
    dim_tipo_movimentacao ||--o{ fato_movimentacao_ba : cod_tipo_mov
```

### Tabelas fato

**`fato_movimentacao_agregada`**: Brasil, dados agrupados.
Grão: competência × UF × seção CNAE × sexo × raça/cor × faixa etária × tipo de movimentação.
Chave primária composta pelas 7 colunas do grão.

| Campo | Tipo | Descrição |
|---|---|---|
| competencia | INTEGER (FK) | Mês de referência AAAAMM |
| cod_uf | SMALLINT (FK) | UF (código IBGE) |
| cod_secao | CHAR(1) (FK) | Seção CNAE (setor econômico) |
| cod_sexo | SMALLINT (FK) | 1 Homem, 3 Mulher, 9 Não identificado |
| cod_raca_cor | SMALLINT (FK) | 1 Branca, 2 Preta, 3 Parda, 4 Amarela, 5 Indígena, 6 Não informada, 9 Não identificado |
| id_faixa_etaria | SMALLINT (FK) | Faixa etária (1 a 7; 9 Não informado) |
| cod_tipo_mov | SMALLINT (FK) | Tipo de movimentação (motivo) |
| qtd_admissoes | INTEGER | Total de admissões |
| qtd_desligamentos | INTEGER | Total de desligamentos |
| saldo | INTEGER | Admissões − desligamentos |
| qtd_salario_valido | INTEGER | Quantidade de salários válidos no grupo |
| soma_salario | NUMERIC(16,2) | Soma dos salários válidos (permite média em qualquer recorte) |
| mediana_salario | NUMERIC(12,2) | Salário mediano do grupo |
| mediana_salario_hora | NUMERIC(10,2) | Salário-hora mediano do grupo |

**`fato_movimentacao_ba`**: Bahia, linha a linha (para o detalhamento).

| Campo | Tipo | Descrição |
|---|---|---|
| id_movimentacao | BIGSERIAL (PK) | Identificador gerado na carga |
| competencia | INTEGER (FK) | Mês AAAAMM |
| cod_municipio | CHAR(6) (FK) | Município (IBGE) |
| cod_uf | SMALLINT (FK) | UF |
| cod_secao | CHAR(1) (FK) | Seção CNAE |
| cod_cbo | CHAR(6) (FK) | Ocupação (CBO 2002) |
| cod_sexo | SMALLINT (FK) | Sexo |
| cod_raca_cor | SMALLINT (FK) | Raça/cor |
| id_faixa_etaria | SMALLINT (FK) | Faixa etária (a idade exata não é gravada) |
| cod_instrucao | SMALLINT (FK) | Grau de instrução |
| cod_tipo_mov | SMALLINT (FK) | Tipo de movimentação |
| saldo | SMALLINT | 1 admissão, −1 desligamento |
| peso | SMALLINT | 1 registro normal, −1 registro cancelado (EXC) |
| origem | CHAR(3) | Arquivo de origem: MOV, FOR ou EXC |
| horas_contratuais | NUMERIC(5,2) | Horas semanais contratadas |
| salario | NUMERIC(12,2) | Salário mensal (NULL quando inválido) |
| salario_hora | NUMERIC(10,2) | salário ÷ (horas × 4,33) |
| fl_salario_valido | BOOLEAN | Salário passou nas regras de qualidade |
| fl_intermitente | BOOLEAN | Trabalho intermitente |
| fl_parcial | BOOLEAN | Trabalho parcial |
| fl_aprendiz | BOOLEAN | Aprendiz |

### Tabelas de dimensão

| Tabela | Chave | Campos | Registros |
|---|---|---|---|
| dim_tempo | competencia INTEGER | ano, mes, nome_mes, data_referencia | 1 |
| dim_regiao | cod_regiao SMALLINT | nome | 6 |
| dim_uf | cod_uf SMALLINT | sigla, nome, cod_regiao (FK) | 28 |
| dim_municipio | cod_municipio CHAR(6) | nome, cod_uf (FK) | 5.659 |
| dim_secao | cod_secao CHAR(1) | descricao | 22 |
| dim_cbo | cod_cbo CHAR(6) | descricao | 2.790 |
| dim_instrucao | cod_instrucao SMALLINT | descricao | 13 |
| dim_sexo | cod_sexo SMALLINT | descricao | 3 |
| dim_raca_cor | cod_raca_cor SMALLINT | descricao | 7 |
| dim_faixa_etaria | id_faixa_etaria SMALLINT | descricao, idade_min, idade_max | 8 |
| dim_tipo_movimentacao | cod_tipo_mov SMALLINT | descricao, classe (Admissão/Desligamento) | 18 |

### Apoio e consumo

- **`controle_carga`**: registro de cada execução (competências, arquivos, linhas lidas e gravadas, relatório completo em JSON).
- **`vw_movimentacao_brasil`** (visão): fato agregada com todas as descrições. **Oculta as medianas de salário de grupos com menos de 5 salários válidos** (LGPD).
- **`vw_movimentacao_ba`**: fato da Bahia com as descrições.
- **`vw_gap_salarial_admissao`**: salário médio de admissão por sexo × raça/cor.

### Quantidade de dados armazenados

Medido no PostgreSQL após a carga de agosto/2026:

| Tabela | Linhas | Tamanho (com índices) |
|---|---|---|
| fato_movimentacao_ba | 176.743 | 25,6 MB |
| fato_movimentacao_agregada | 85.641 | 10,4 MB |
| dim_municipio | 5.659 | 0,5 MB |
| dim_cbo | 2.790 | 0,3 MB |
| Demais 9 dimensões | 106 | 0,3 MB |
| **Banco completo** | | **44,6 MB** |

**Projeção para os 6 meses carregados:** cerca de 36 MB por mês de fatos, ou seja,
aproximadamente **215 MB**, dentro do limite de 1 GB do plano gratuito.

---

## 5. Infraestrutura

| Item | Detalhe |
|---|---|
| Nuvem | Aiven (plano gratuito) |
| Serviço | PostgreSQL 16 gerenciado, 1 nó, 1 GB de disco |
| Ferramenta de provisionamento | Terraform 1.5+ com o provider oficial `aiven/aiven` (v4) |
| Processamento | Python 3.11+ (Pandas, NumPy, psycopg2, py7zr), executado localmente |
| Visualização | Streamlit (Plotly), publicado no Streamlit Community Cloud |
| Versionamento | Git / GitHub |

**Recursos provisionados pelo Terraform** (pasta `terraform/`):

| Recurso | O que cria |
|---|---|
| `aiven_pg.caged` | O serviço PostgreSQL na Aiven (plano, região e versão definidos em variáveis) |
| `aiven_pg_database.caged` | O banco `caged` dentro do serviço, usado pelo ETL |

**Arquivos:**
- `main.tf` → provider e recursos
- `variables.tf` → parâmetros (token, projeto, plano, região, versão); o token é marcado como `sensitive`
- `outputs.tf` → endereço, porta, usuário e a `database_url` (senha marcada como `sensitive`)
- `terraform.tfvars.example` → modelo para preencher as credenciais

As tabelas não são criadas pelo Terraform: o ETL executa `sql/schema.sql` (idempotente) a cada carga. Assim, o Terraform cuida só da infraestrutura e o código cuida da estrutura dos dados.

## 6. Segurança das informações

**Estratégia:** nenhuma credencial é escrita no código. Todas ficam em arquivos locais que o Git ignora, e o repositório só traz **modelos** desses arquivos, sem valores reais.

| Credencial | Onde fica | Protegida por |
|---|---|---|
| Token de API da Aiven | `terraform/terraform.tfvars` | `.gitignore` (`*.tfvars`) |
| Senha e endereço do banco | `.env` (`DATABASE_URL`) | `.gitignore` (`.env`) |
| Senha do banco no painel | Área de segredos do Streamlit Cloud / `dashboard/.streamlit/secrets.toml` | Fica na plataforma; `secrets.toml` no `.gitignore` |
| Estado do Terraform (contém a senha do banco) | `terraform/terraform.tfstate` | `.gitignore` (`*.tfstate`) |

Outras medidas:
- **Modelos sem segredo:** `terraform.tfvars.example` e `.env.example` mostram o formato esperado, com valores fictícios.
- **Variáveis sensíveis:** o token e a senha são marcados como `sensitive` no Terraform e não aparecem na tela no `plan` nem no `apply`. A senha só é exibida com `terraform output -raw`.
- **Código lê do ambiente:** `etl/config.py` monta a conexão a partir de `DATABASE_URL` (ou `PGHOST`, `PGPASSWORD` etc.). Trocar a senha não exige mudar código.
- **Conexão criptografada:** `sslmode=require` em toda conexão com o banco.
- **Se uma credencial vazar:** gerar um novo token na Aiven e redefinir a senha do serviço. Apagar o arquivo não basta, porque ele fica no histórico do Git.

## 7. Os 5 V's aplicados ao Novo CAGED

| V | Como aparece nesta base | O que o projeto fez |
|---|---|---|
| **Volume** | Cerca de 4,4 milhões de linhas e 465 MB por mês (51 MB compactado). 6 meses brutos passam de 2,7 GB, quase 3 vezes o limite de 1 GB do plano gratuito da Aiven | Leitura em blocos de 500 mil linhas só com 18 das 28 colunas; Brasil **agregado** (de 4,4 milhões para cerca de 86 mil linhas por mês) e só a Bahia linha a linha. 6 meses ocupam cerca de 215 MB. Não foi usada amostragem, para não perder grupos pequenos (indígenas, amarelos) |
| **Variedade** | Texto delimitado (`.txt`), compactado em `.7z`; dicionário em planilha `.xlsx` com 22 abas de formatos diferentes; relatório de carga em JSON | Cada formato tem leitor próprio (Pandas, py7zr, openpyxl). O layout vira as 11 tabelas de dimensão. Detalhes na seção 8 |
| **Velocidade** | O MTE publica um arquivo novo por mês, mais arquivos de correção (FOR e EXC) que alteram meses anteriores | Processamento em **lote mensal**, idempotente: recarregar um mês apaga e regrava só aquele mês. As correções são aplicadas na competência a que pertencem |
| **Veracidade** | Salários de até R$ 2,6 bilhões (erros de digitação), salários zerados ou não mensais, idades nulas, códigos sem zeros à esquerda, 224.799 linhas idênticas | Regras de qualidade (salário válido entre 0,3 e 150 salários mínimos), tipagem correta, chaves estrangeiras, controle de carga e **validação externa**: o saldo de agosto/2026 bate com o número oficial do MTE (+165.827) |
| **Valor** | Sexo e raça/cor em todas as linhas, junto com salário, setor, ocupação e município | Indicadores interseccionais de diferença salarial, participação nas admissões e rotatividade por grupo (ODS 5 e ODS 18), no painel online |

## 8. Classificação dos tipos de dados

| Dado | Tipo | Formato | Uso no projeto |
|---|---|---|---|
| Microdados CAGEDMOV, CAGEDFOR, CAGEDEXC | **Estruturado** | `.txt` delimitado por `;`, esquema fixo de 28/30 colunas | Fonte das tabelas fato |
| Layout do Novo CAGED | **Semi-estruturado** | `.xlsx` com 22 abas, cada uma com cabeçalhos e organização próprios, linhas de título e notas misturadas aos códigos | Fonte das 11 dimensões (`etl/dimensoes.py` interpreta cada aba) |
| Relatório de carga | **Semi-estruturado** | JSON aninhado (`docs/relatorios/*.json` e coluna `controle_carga.relatorio_json`) | Rastreabilidade de cada execução |
| Arquivos `.7z` | Contêiner binário compactado | 7-Zip | Descompactados no `extract.py` |
| Descrições de CBO, CNAE e motivo de movimentação | Texto curto dentro de dado estruturado | Campo texto | Rótulos das dimensões |

**Dados não estruturados** (texto livre, imagem, áudio) **não existem na base** do CAGED: os
microdados não trazem justificativas ou descrições abertas. Por isso não foram usados.

## 9. Escolha do banco (relacional vs. não relacional)

**Escolha:** banco **relacional** (PostgreSQL gerenciado pela Aiven), com modelo estrela.

| Critério | Relacional (PostgreSQL) | Não relacional (ex.: OpenSearch) |
|---|---|---|
| Forma do dado | Esquema fixo e conhecido (layout oficial do MTE): encaixe natural | Ideal para documentos de formato variável, logs e texto livre, que a base não tem |
| Consultas do painel | Agregações "medida por dimensões" com `GROUP BY`, `JOIN` e `percentile_cont` (mediana exata) | Agregações possíveis, mas sem JOIN entre fatos e dimensões; exigiria desnormalizar tudo |
| Veracidade | Chaves primárias e estrangeiras impedem grupos repetidos e códigos inexistentes | Sem integridade referencial |
| Espaço (limite de 1 GB) | Fatos guardam só códigos pequenos (SMALLINT, CHAR) e as descrições ficam uma vez nas dimensões | Documentos desnormalizados repetem as descrições em cada registro e ocupam mais espaço |
| Custo | Plano gratuito disponível | No guia, o OpenSearch é opcional |

O OpenSearch (opcional no guia) só se justificaria com busca textual ou dados semi-estruturados
volumosos. Como o único dado semi-estruturado é o relatório de carga, ele cabe numa coluna de texto
do próprio PostgreSQL.

## 10. Regras de negócio e métricas interseccionais

As regras ficam em `dashboard/regras.py` (indicadores) e `etl/config.py` / `etl/transform.py`
(qualidade). As de qualidade estão descritas na seção 2 e em `docs/DECISOES.md`.

| Regra | Fórmula / definição | Por quê |
|---|---|---|
| **R1** Grupos interseccionais | Negra(o) = raça/cor **Preta + Parda**. Grupos: Homem branco, Mulher branca, Homem negro, Mulher negra | Critério do IBGE para população negra; permite o cruzamento gênero × raça pedido pelo guia |
| **R2** Saldo | `admissões − desligamentos` | Indicador oficial do CAGED |
| **R3** Rotatividade (aproximação) | `desligamentos ÷ admissões × 100` | A taxa oficial de rotatividade divide pelo estoque de vínculos, que só a RAIS tem. Com o CAGED, a relação entre desligamentos e admissões mostra se o grupo perde vagas (acima de 100) ou ganha (abaixo de 100) |
| **R4** Desligamento a pedido | `desligamentos tipo 40 ÷ desligamentos × 100` | Separa a saída voluntária da demissão |
| **R5** Salário médio | `Σ soma_salario ÷ Σ qtd_salario_valido` | Média exata em qualquer recorte, porque a fato guarda soma e quantidade |
| **R6** Salário mediano e salário-hora mediano | Mediana ponderada das medianas dos grupos da fato agregada (peso = salários válidos). Na Bahia, mediana exata (`percentile_cont`) | A mediana é robusta a valores extremos, mas não pode ser recomposta depois de agregada. A ponderação é a melhor aproximação possível sem guardar todas as linhas |
| **R7** Diferença salarial | `(valor do grupo ÷ valor do Homem branco − 1) × 100` | Referência: o grupo historicamente mais bem remunerado |
| **R8** Participação nas admissões | `admissões do grupo ÷ admissões totais × 100` | Mede o acesso de cada grupo ao emprego formal |
| **R9** Supressão LGPD | Salário só é exibido em recortes com pelo menos 5 salários válidos | Evita expor a remuneração de poucas pessoas |
| **R10** Fonte do salário | Admissão (padrão), desligamento ou ambos | O boletim do MTE usa o salário de admissão |
| **Salário-hora** (ETL) | `salário ÷ (horas contratuais × 4,33)` | Compara jornadas diferentes (diferença salarial por hora trabalhada, como sugere o guia) |

## 11. Painel dinâmico

Código em `dashboard/`, publicado no **Streamlit Community Cloud**, lendo do PostgreSQL da Aiven.

**Indicadores principais (5):** saldo de empregos, rotatividade, participação de mulheres negras nas admissões,
diferença no salário médio e diferença no salário-hora (mulher negra em relação a homem branco).

**Interatividade:**
- **Filtros cruzados** na barra lateral: período (mês/ano), região, UF, setor CNAE, sexo, raça/cor e faixa etária. Todos os gráficos e indicadores respondem juntos.
- **Seletor de métrica:** salário médio, salário mediano, salário-hora mediano, rotatividade, desligamento a pedido, saldo ou admissões. Os gráficos são redesenhados com a métrica escolhida.
- **Seletor de comparação** na evolução mensal: grupo interseccional, sexo ou raça/cor.
- **Detalhamento:** Brasil → Região → UF → Setor e, na Bahia, → Município → Ocupação (CBO), sempre com os 4 grupos interseccionais.
- **Tabela** com agrupamento escolhido pelo usuário e download em CSV.
- Aba com as **regras de negócio e LGPD**, para consulta durante a apresentação.

**Abas:**
1. *Visão interseccional:* métrica por raça/cor × sexo, diferença salarial dos 4 grupos, evolução mensal e mapa de calor faixa etária × grupo.
2. *Detalhamento por região e setor.*
3. *Tabela de dados.*
4. *Regras de negócio e LGPD.*

**Disponibilidade:** se o banco não responder (por exemplo, serviço gratuito desligado), o painel
avisa na tela e usa a cópia da base tratada em `data/processed/`. A apresentação não fica sem dados.

**Segurança:** a `DATABASE_URL` fica na área de segredos (*Secrets*) do Streamlit Cloud (ou em
`dashboard/.streamlit/secrets.toml` / `.env` localmente, ambos fora do Git). A conexão usa SSL.

## 12. Como reproduzir

### Pré-requisitos
- Python 3.11+
- Terraform 1.5+
- Git
- Conta gratuita na Aiven e um token de API (*User profile → Tokens*)
- Os arquivos do CAGED (baixados automaticamente do FTP, ou colocados à mão em `data/raw/`)

### Sequência geral
1. Provisionar o banco com Terraform
2. Configurar as credenciais no `.env`
3. Rodar o ETL (extração → tratamento → carga)
4. Conferir a carga no banco

Os comandos abaixo são para o PowerShell (Windows). No Linux/Mac, troque `copy` por `cp` e `.venv\Scripts\activate` por `source .venv/bin/activate`.

### Passo 1: provisionar o banco (Terraform)
```powershell
cd terraform
copy terraform.tfvars.example terraform.tfvars   # preencher token e projeto
terraform init
terraform plan
terraform apply
terraform output -raw database_url               # copiar para o .env
cd ..
```

### Passo 2: configurar as credenciais
```powershell
copy .env.example .env    # colar a DATABASE_URL obtida no passo anterior
```

### Passo 3: rodar o ETL
```powershell
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt

# carga usada no projeto: 6 meses (março a agosto de 2026)
python etl\pipeline.py --competencias 202603 202604 202605 202606 202607 202608

python etl\pipeline.py --competencias 202608     # só um mês
```

Cada mês baixa cerca de 51 MB e é processado separadamente. Os 6 meses ocupam cerca de 215 MB
no banco, dentro do limite de 1 GB.

Resultado esperado para agosto/2026: `saldo: 165827` (igual ao número oficial do MTE).

Se o FTP estiver fora do ar, coloque os arquivos `.7z` (ou as pastas já
descompactadas) e o layout em `data/raw/` e rode com `--sem-download`.
Para só gerar os CSVs tratados, sem banco, use `--sem-banco`.

### Passo 4: conferir
```sql
SELECT * FROM controle_carga ORDER BY id_carga DESC LIMIT 1;
SELECT * FROM vw_gap_salarial_admissao;
SELECT competencia, COUNT(*) FROM fato_movimentacao_agregada GROUP BY 1 ORDER BY 1;  -- 6 meses
```

### Passo 5: rodar o painel localmente
```powershell
pip install -r dashboard\requirements.txt
streamlit run dashboard\app.py      # lê a DATABASE_URL do .env
```

### Passo 6: publicar no Streamlit Community Cloud
1. Entrar em https://share.streamlit.io com a conta do GitHub.
2. **Create app** → repositório `LuccaBN/caged-equidade`, branch `main`, arquivo `dashboard/app.py`.
3. Em **Advanced settings → Secrets** (configurações avançadas → segredos), colar `DATABASE_URL = "postgresql://..."` (o valor de `terraform output -raw database_url`).
4. Clicar em **Deploy** (publicar). Copiar o link gerado para o topo deste README.

---

## LGPD

- Os microdados já são publicados sem identificação (sem nome, CPF, PIS ou CNPJ).
- A idade exata não é gravada, só a faixa etária.
- As visões de consumo ocultam as medianas de salário de grupos com menos de 5 registros, e o painel aplica a mesma regra a qualquer recorte exibido (R9).
- Base legal: dados públicos disponibilizados pelo poder público em formato aberto (LGPD, art. 7º, §§ 3º e 4º), usados para finalidade compatível com a publicação (estudo de políticas de equidade). Princípios aplicados: finalidade, necessidade/minimização (só 18 das 28 colunas; faixa etária no lugar da idade) e segurança (credenciais fora do código, conexão com SSL).
- Credenciais nunca vão para o GitHub: `.env`, `*.tfvars`, `*.tfstate` e `secrets.toml` estão no `.gitignore`.
