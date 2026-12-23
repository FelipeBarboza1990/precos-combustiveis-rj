"""Configurações do projeto: caminhos, arquivos da ANP, produtos e recortes regionais."""

import logging
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIR_RAW = RAIZ / "data" / "raw"
DIR_PROCESSED = RAIZ / "data" / "processed"
DIR_SQL = RAIZ / "sql"
DIR_REPORTS = RAIZ / "reports"
DIR_DOCS = RAIZ / "docs"
CAMINHO_BANCO = RAIZ / "data" / "combustiveis_rj.db"

# Fonte: ANP, Série Histórica de Preços de Combustíveis e de GLP (levantamento
# semanal de preços por posto). Página com todos os arquivos:
# https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis
URL_BASE_ANP = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc"

# Arquivos semestrais de combustíveis automotivos (ZIP com um CSV dentro):
# gasolina, gasolina aditivada, etanol, diesel, diesel S10 e GNV.
ARQUIVOS_SEMESTRAIS = [
    "dsas/ca/ca-2024-01.zip",
    "dsas/ca/ca-2024-02.zip",
    "dsas/ca/ca-2025-01.zip",
    "dsas/ca/ca-2025-02.zip",
    "dsas/ca/ca-2026-01.zip",
]

# O 2º semestre de 2026 ainda não tem arquivo semestral; a ANP publica os meses
# em dois CSVs (gasolina/etanol e diesel/GNV). Os nomes não seguem um padrão
# fixo, por isso ficam listados um a um, como aparecem na página da ANP.
ARQUIVOS_MENSAIS = [
    "dsan/2026/07-dados-abertos-precos-gasolina-etanol.csv",
    "dsan/2026/07-dados-abertos-precos-diesel-gnv.csv",
    "dsan/2026/08-dados-abertos-precos-2026-08-gasolina-etanol.csv",
    "dsan/2026/08-dados-abertos-precos-2026-08-diesel-gnv.csv",
    "dsan/2026/09-dados-abertos-precos-2026-09-gasolina-etanol.csv",
    "dsan/2026/09-dados-abertos-precos-2026-09-diesel-gnv.csv",
    "dsan/2026/10-gasolina-etanol.csv",
    "dsan/2026/10-diesel-gnv.csv",
    "dsan/2026/11-gasolina-etanol.csv",
    "dsan/2026/11-diesel-gnv.csv",
]

# Nomes oficiais e códigos IBGE dos 92 municípios do RJ. A ANP grava o município
# em maiúsculas e sem acento ("NOVA IGUACU"); o código e o nome com acento vêm daqui.
URL_IBGE_MUNICIPIOS = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/33/municipios"
ARQ_IBGE_MUNICIPIOS = DIR_RAW / "municipios_rj_ibge.json"

UF = "RJ"

# Produtos analisados, como aparecem na coluna "Produto" da ANP -> nome curto.
# Ficam de fora gasolina aditivada, diesel S500 ("DIESEL") e GNV.
PRODUTOS = {
    "GASOLINA": "gasolina",
    "ETANOL": "etanol",
    "DIESEL S10": "diesel_s10",
}

# Regra prática da paridade: o etanol rende cerca de 70% da gasolina por litro,
# então compensa abastecer com etanol quando etanol / gasolina <= 0,70.
LIMITE_PARIDADE = 0.70

CAPITAL = "Rio de Janeiro"

# Municípios da Baixada Fluminense (mesma lista de 13 municípios usada pelo
# ISP-RJ). A pesquisa da ANP cobre só parte deles; o transform registra no log
# quais aparecem nos dados.
BAIXADA_FLUMINENSE = [
    "Belford Roxo",
    "Duque de Caxias",
    "Guapimirim",
    "Itaguaí",
    "Japeri",
    "Magé",
    "Mesquita",
    "Nilópolis",
    "Nova Iguaçu",
    "Paracambi",
    "Queimados",
    "São João de Meriti",
    "Seropédica",
]


def configurar_log() -> None:
    """Configura o logging do pipeline (hora, nível e mensagem)."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
