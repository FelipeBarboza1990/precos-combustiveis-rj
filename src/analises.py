"""Executa as consultas de sql/analises.sql, aplica a regra dos 70% e salva tudo em reports/."""

import logging
import sqlite3
from pathlib import Path

import pandas as pd

from src.config import CAMINHO_BANCO, DIR_REPORTS, DIR_SQL, configurar_log
from src.load import conectar
from src.paridade import adicionar_paridade, resumir_paridade

logger = logging.getLogger(__name__)

MARCADOR = "-- @"


def ler_consultas(caminho: Path = DIR_SQL / "analises.sql") -> dict[str, str]:
    """Separa o arquivo SQL em consultas nomeadas, usando as linhas '-- @nome'."""
    consultas: dict[str, list[str]] = {}
    nome_atual = None
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if linha.startswith(MARCADOR):
            nome_atual = linha.removeprefix(MARCADOR).strip()
            consultas[nome_atual] = []
        elif nome_atual is not None:
            consultas[nome_atual].append(linha)
    return {nome: "\n".join(linhas).strip() for nome, linhas in consultas.items()}


def executar_consultas(conexao: sqlite3.Connection, consultas: dict[str, str]) -> dict[str, pd.DataFrame]:
    """Roda cada consulta e devolve os resultados pelo nome."""
    return {nome: pd.read_sql_query(sql, conexao) for nome, sql in consultas.items()}


def analisar_paridade(resultados: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Aplica a regra dos 70% às séries semanais do estado e de cada município."""
    estado = adicionar_paridade(resultados["q07_etanol_gasolina_semanal_rj"])
    estado["ano"] = estado["semana"].str[:4]
    resumo_estado = pd.concat(
        [resumir_paridade(estado, "ano"), resumir_paridade(estado).rename(columns={"recorte": "ano"})],
        ignore_index=True,
    )

    municipios = adicionar_paridade(resultados["q08_etanol_gasolina_semanal_municipios"])
    resumo_municipios = resumir_paridade(municipios, "nome").sort_values(
        "pct_semanas_etanol_compensa", ascending=False
    )

    # Por posto: a base tem uma linha por posto e dia (milhares de linhas), por
    # isso só o resumo vai para reports/.
    postos = adicionar_paridade(resultados.pop("q13_etanol_gasolina_postos_12m"))
    total_postos = resumir_paridade(postos, unidade="coletas").rename(columns={"recorte": "nome"})
    total_postos["nome"] = "Estado do RJ"
    resumo_postos = pd.concat([total_postos, resumir_paridade(postos, "nome", "coletas")],
                              ignore_index=True)
    return {
        "q07_etanol_gasolina_semanal_rj": estado,
        "q11_paridade_resumo_rj": resumo_estado,
        "q12_paridade_municipios_12m": resumo_municipios,
        "q13_paridade_postos_12m": resumo_postos,
    }


def salvar_reports(resultados: dict[str, pd.DataFrame], destino: Path) -> None:
    """Grava cada resultado como CSV em `destino`, com no máximo 4 casas decimais."""
    destino.mkdir(parents=True, exist_ok=True)
    for nome, tabela in resultados.items():
        tabela.round(4).to_csv(destino / f"{nome}.csv", index=False, encoding="utf-8")
        logger.info("%s: %d linhas", nome, len(tabela))


def main() -> None:
    """Executa as análises sobre data/combustiveis_rj.db e grava reports/."""
    configurar_log()
    if not CAMINHO_BANCO.exists():
        raise FileNotFoundError(f"{CAMINHO_BANCO} não existe. Rode antes: python -m src.load")
    conexao = conectar(CAMINHO_BANCO)
    try:
        resultados = executar_consultas(conexao, ler_consultas())
    finally:
        conexao.close()
    resultados.update(analisar_paridade(resultados))
    salvar_reports(resultados, DIR_REPORTS)


if __name__ == "__main__":
    main()
