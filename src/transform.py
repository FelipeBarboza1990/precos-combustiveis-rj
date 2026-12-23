"""Transformação: lê os arquivos da ANP, fica só com o RJ e limpa preços, datas e nomes."""

import json
import logging
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd

from src.config import (
    ARQ_IBGE_MUNICIPIOS,
    BAIXADA_FLUMINENSE,
    CAPITAL,
    DIR_PROCESSED,
    DIR_RAW,
    PRODUTOS,
    UF,
    configurar_log,
)

logger = logging.getLogger(__name__)

# Colunas da ANP usadas no projeto -> nome no projeto. Endereço, CEP e valor de
# compra (quase sempre vazio) ficam de fora.
COLUNAS = {
    "Estado - Sigla": "uf",
    "Municipio": "municipio_anp",
    "Revenda": "revenda",
    "CNPJ da Revenda": "cnpj",
    "Produto": "produto_anp",
    "Data da Coleta": "data",
    "Valor de Venda": "preco",
    "Bandeira": "bandeira",
}


def ler_arquivo_anp(caminho: Path) -> pd.DataFrame:
    """Lê um arquivo da ANP (CSV ou ZIP com um CSV dentro): separador ';', UTF-8 com BOM.

    Tudo é lido como texto; a conversão de tipos fica para depois, em limpar_precos.
    """
    opcoes = {"sep": ";", "encoding": "utf-8-sig", "dtype": str, "usecols": list(COLUNAS)}
    if caminho.suffix == ".zip":
        with zipfile.ZipFile(caminho) as arquivo_zip:
            with arquivo_zip.open(arquivo_zip.namelist()[0]) as arquivo:
                base = pd.read_csv(arquivo, **opcoes)
    else:
        base = pd.read_csv(caminho, **opcoes)
    return base.rename(columns=COLUNAS)


def converter_preco(valores: pd.Series) -> pd.Series:
    """Converte preços no formato brasileiro ('6,79') para número (6.79)."""
    return pd.to_numeric(valores.str.strip().str.replace(",", ".", regex=False), errors="raise")


def converter_data(valores: pd.Series) -> pd.Series:
    """Converte datas 'dd/mm/aaaa' em datetime; formato diferente gera erro."""
    return pd.to_datetime(valores.str.strip(), format="%d/%m/%Y")


def inicio_da_semana(datas: pd.Series) -> pd.Series:
    """Segunda-feira da semana de cada data. A ANP coleta os preços de segunda a sábado."""
    return datas - pd.to_timedelta(datas.dt.day_of_week, unit="D")


def chave_nome(nome: str) -> str:
    """Chave de comparação de nomes: sem acento, maiúscula e sem espaços extras."""
    decomposto = unicodedata.normalize("NFKD", " ".join(str(nome).split()))
    return decomposto.encode("ascii", "ignore").decode("ascii").upper()


def limpar_cnpj(valores: pd.Series) -> pd.Series:
    """Deixa só os dígitos do CNPJ: ' 06.003.183/0001-85' e '06003183000185' viram o mesmo."""
    return valores.str.replace(r"\D", "", regex=True)


def limpar_precos(base: pd.DataFrame, uf: str = UF, produtos: dict[str, str] = PRODUTOS) -> pd.DataFrame:
    """Filtra a UF e os produtos analisados e converte os tipos.

    Retorna uma linha por posto, produto e data de coleta.
    """
    limpa = base.dropna(how="all")  # o arquivo 2025-01 termina com milhares de linhas vazias
    limpa = limpa[limpa["uf"].str.strip() == uf]
    limpa = limpa[limpa["produto_anp"].str.strip().isin(produtos)].copy()

    limpa["produto"] = limpa["produto_anp"].str.strip().map(produtos)
    limpa["preco"] = converter_preco(limpa["preco"])
    limpa["data"] = converter_data(limpa["data"])
    limpa["semana"] = inicio_da_semana(limpa["data"])
    limpa["cnpj"] = limpar_cnpj(limpa["cnpj"])
    limpa["chave_municipio"] = limpa["municipio_anp"].map(chave_nome)
    limpa["revenda"] = limpa["revenda"].str.strip()
    limpa["bandeira"] = limpa["bandeira"].str.strip().str.upper()
    limpa["bandeira_branca"] = limpa["bandeira"] == "BRANCA"

    if (limpa["preco"] <= 0).any():
        raise ValueError("Há preços menores ou iguais a zero")
    duplicadas = limpa.duplicated(["cnpj", "produto", "data"])
    if duplicadas.any():
        logger.warning("Removidas %d coletas duplicadas (mesmo posto, produto e dia)", duplicadas.sum())
        limpa = limpa[~duplicadas]

    colunas = ["data", "semana", "chave_municipio", "cnpj", "revenda", "produto", "preco",
               "bandeira", "bandeira_branca"]
    return limpa[colunas].reset_index(drop=True)


def ler_municipios_ibge(caminho: Path) -> pd.DataFrame:
    """Lê o JSON da API de localidades do IBGE: código e nome oficial de cada município."""
    registros = json.loads(caminho.read_text(encoding="utf-8"))
    return pd.DataFrame(
        {
            "id_municipio": [int(registro["id"]) for registro in registros],
            "nome": [registro["nome"] for registro in registros],
        }
    )


def classificar_recorte(nome: str) -> str:
    """Recorte regional usado nas comparações: capital, Baixada ou demais municípios."""
    if chave_nome(nome) == chave_nome(CAPITAL):
        return "Capital"
    if chave_nome(nome) in {chave_nome(municipio) for municipio in BAIXADA_FLUMINENSE}:
        return "Baixada Fluminense"
    return "Demais municípios"


def montar_dim_municipio(precos: pd.DataFrame, ibge: pd.DataFrame) -> pd.DataFrame:
    """Municípios que aparecem na pesquisa da ANP, com código e nome oficial do IBGE."""
    ibge = ibge.assign(chave_municipio=ibge["nome"].map(chave_nome))
    presentes = pd.DataFrame({"chave_municipio": precos["chave_municipio"].unique()})
    municipios = presentes.merge(ibge, on="chave_municipio", how="left", validate="one_to_one")
    sem_codigo = municipios.loc[municipios["id_municipio"].isna(), "chave_municipio"].tolist()
    if sem_codigo:
        raise ValueError(f"Municípios da ANP sem correspondência no IBGE: {sem_codigo}")
    municipios["id_municipio"] = municipios["id_municipio"].astype("int64")
    municipios["recorte"] = municipios["nome"].map(classificar_recorte)
    return municipios.sort_values("chave_municipio").reset_index(drop=True)


def montar_fato(precos: pd.DataFrame, dim_municipio: pd.DataFrame) -> pd.DataFrame:
    """Tabela fato: troca a chave de texto do município pelo código IBGE."""
    codigos = dict(zip(dim_municipio["chave_municipio"], dim_municipio["id_municipio"]))
    fato = precos.assign(id_municipio=precos["chave_municipio"].map(codigos))
    fato["data"] = fato["data"].dt.strftime("%Y-%m-%d")
    fato["semana"] = fato["semana"].dt.strftime("%Y-%m-%d")
    fato["bandeira_branca"] = fato["bandeira_branca"].astype(int)
    colunas = ["data", "semana", "id_municipio", "cnpj", "revenda", "produto", "preco",
               "bandeira", "bandeira_branca"]
    return fato[colunas].sort_values(["data", "id_municipio", "cnpj", "produto"])


def arquivos_brutos(diretorio: Path = DIR_RAW) -> list[Path]:
    """Arquivos de preços em data/raw (ZIPs semestrais e CSVs mensais)."""
    arquivos = sorted(diretorio.glob("*.zip")) + sorted(diretorio.glob("*.csv"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum arquivo em {diretorio}. Rode antes: python -m src.extract")
    return arquivos


def main() -> None:
    """Lê todos os arquivos brutos e grava as tabelas do RJ em data/processed/."""
    configurar_log()
    partes = []
    for caminho in arquivos_brutos():
        parte = limpar_precos(ler_arquivo_anp(caminho))
        logger.info("%s: %d coletas no RJ", caminho.name, len(parte))
        partes.append(parte)
    precos = pd.concat(partes, ignore_index=True)
    duplicadas = precos.duplicated(["cnpj", "produto", "data"])
    if duplicadas.any():
        raise ValueError(f"{duplicadas.sum()} coletas aparecem em mais de um arquivo")

    dim_municipio = montar_dim_municipio(precos, ler_municipios_ibge(ARQ_IBGE_MUNICIPIOS))
    baixada = dim_municipio.loc[dim_municipio["recorte"] == "Baixada Fluminense", "nome"].tolist()
    logger.info("%d municípios na pesquisa; da Baixada: %s", len(dim_municipio), ", ".join(baixada))
    fato = montar_fato(precos, dim_municipio)
    logger.info("Coletas: %d, de %s a %s", len(fato), fato["data"].min(), fato["data"].max())

    tabelas = {"dim_municipio": dim_municipio.drop(columns="chave_municipio"), "fato_precos": fato}
    DIR_PROCESSED.mkdir(parents=True, exist_ok=True)
    for nome, tabela in tabelas.items():
        tabela.to_csv(DIR_PROCESSED / f"{nome}.csv", index=False, encoding="utf-8")
        logger.info("Gravado %s.csv (%d linhas)", nome, len(tabela))


if __name__ == "__main__":
    main()
