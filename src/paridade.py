"""Regra dos 70%: em que semanas compensou abastecer com etanol em vez de gasolina.

O etanol rende cerca de 70% da gasolina por litro. Por isso, a conta prática é:
se o preço do etanol dividido pelo da gasolina for no máximo 0,70, o etanol compensa.
"""

import pandas as pd

from src.config import LIMITE_PARIDADE


def razao_etanol_gasolina(etanol: pd.Series, gasolina: pd.Series) -> pd.Series:
    """Preço do etanol dividido pelo preço da gasolina."""
    return etanol / gasolina


def etanol_compensa(razao: pd.Series, limite: float = LIMITE_PARIDADE) -> pd.Series:
    """True quando a razão etanol/gasolina é menor ou igual ao limite.

    A razão é arredondada em 4 casas antes da comparação: 4,20 / 6,00 dá
    0,7000000000000001 em ponto flutuante e precisa contar como 0,70.
    """
    return razao.round(4) <= limite


def adicionar_paridade(semanal: pd.DataFrame) -> pd.DataFrame:
    """Recebe preços semanais (colunas etanol e gasolina) e acrescenta razão e regra.

    Semanas sem um dos dois preços são descartadas, porque não dá para comparar.
    """
    completa = semanal.dropna(subset=["etanol", "gasolina"]).copy()
    completa["razao"] = razao_etanol_gasolina(completa["etanol"], completa["gasolina"])
    completa["etanol_compensa"] = etanol_compensa(completa["razao"])
    return completa.reset_index(drop=True)


def resumir_paridade(comparacoes: pd.DataFrame, grupo: str | None = None,
                     unidade: str = "semanas") -> pd.DataFrame:
    """Conta em quantas comparações o etanol compensou, no total ou por `grupo`.

    `comparacoes` precisa já ter as colunas de adicionar_paridade. `unidade` só
    dá nome às colunas: "semanas" para séries semanais, "coletas" para postos.
    """
    if grupo:
        chave = comparacoes[grupo]
    else:
        chave = pd.Series("Todo o período", index=comparacoes.index)
    resumo = comparacoes.groupby(chave).agg(
        total=("razao", "size"),
        etanol_compensa=("etanol_compensa", "sum"),
        razao_media=("razao", "mean"),
        razao_minima=("razao", "min"),
        razao_maxima=("razao", "max"),
    )
    resumo["pct_etanol_compensa"] = 100 * resumo["etanol_compensa"] / resumo["total"]
    resumo = resumo.rename(columns={
        "total": unidade,
        "etanol_compensa": f"{unidade}_etanol_compensa",
        "pct_etanol_compensa": f"pct_{unidade}_etanol_compensa",
    })
    resumo.index.name = grupo or "recorte"
    return resumo.reset_index()
