"""Carga: cria as tabelas no SQLite e insere os dados processados do RJ."""

import logging
import sqlite3
from pathlib import Path

import pandas as pd

from src.config import CAMINHO_BANCO, DIR_PROCESSED, DIR_SQL, configurar_log

logger = logging.getLogger(__name__)

# Dimensão antes da fato, por causa da chave estrangeira.
ORDEM_CARGA = ["dim_municipio", "fato_precos"]


def conectar(caminho: Path | str) -> sqlite3.Connection:
    """Abre a conexão com o SQLite com checagem de chave estrangeira ligada."""
    conexao = sqlite3.connect(caminho)
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


def criar_schema(conexao: sqlite3.Connection, caminho_sql: Path = DIR_SQL / "schema.sql") -> None:
    """Executa o schema.sql, que apaga e recria as tabelas."""
    conexao.executescript(caminho_sql.read_text(encoding="utf-8"))


def carregar_tabelas(conexao: sqlite3.Connection, tabelas: dict[str, pd.DataFrame]) -> None:
    """Recria o schema e insere as tabelas na ordem certa, em uma única transação."""
    criar_schema(conexao)
    with conexao:
        for nome in ORDEM_CARGA:
            tabelas[nome].to_sql(nome, conexao, if_exists="append", index=False)
            logger.info("Carregada %s (%d linhas)", nome, len(tabelas[nome]))


def ler_processados(diretorio: Path = DIR_PROCESSED) -> dict[str, pd.DataFrame]:
    """Lê os CSVs gerados pelo transform. O CNPJ é lido como texto para não perder zeros à esquerda."""
    tabelas = {}
    for nome in ORDEM_CARGA:
        caminho = diretorio / f"{nome}.csv"
        if not caminho.exists():
            raise FileNotFoundError(f"{caminho} não existe. Rode antes: python -m src.transform")
        tabelas[nome] = pd.read_csv(caminho, dtype={"cnpj": str})
    return tabelas


def main() -> None:
    """Carrega data/processed/*.csv em data/combustiveis_rj.db."""
    configurar_log()
    tabelas = ler_processados()
    conexao = conectar(CAMINHO_BANCO)
    try:
        carregar_tabelas(conexao, tabelas)
    finally:
        conexao.close()
    logger.info("Banco pronto em %s", CAMINHO_BANCO)


if __name__ == "__main__":
    main()
