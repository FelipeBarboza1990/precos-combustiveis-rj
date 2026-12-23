"""Extração: baixa os arquivos semestrais e mensais da série histórica de preços da ANP."""

import logging
import time
from pathlib import Path

import requests

from src.config import (
    ARQ_IBGE_MUNICIPIOS,
    ARQUIVOS_MENSAIS,
    ARQUIVOS_SEMESTRAIS,
    DIR_RAW,
    URL_BASE_ANP,
    URL_IBGE_MUNICIPIOS,
    configurar_log,
)

logger = logging.getLogger(__name__)

# O servidor da ANP responde 403 para clientes sem User-Agent de navegador.
CABECALHOS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
}


def baixar_arquivo(url: str, destino: Path, tentativas: int = 3) -> Path:
    """Baixa `url` para `destino`, tentando de novo se a resposta vier vazia ou falhar."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    for tentativa in range(1, tentativas + 1):
        try:
            resposta = requests.get(url, headers=CABECALHOS, timeout=180)
            resposta.raise_for_status()
            if not resposta.content:
                raise ValueError("resposta vazia (0 bytes)")
            destino.write_bytes(resposta.content)
            logger.info("Baixado %s (%d KB)", destino.name, len(resposta.content) // 1024)
            return destino
        except (requests.RequestException, ValueError) as erro:
            logger.warning("Tentativa %d/%d falhou para %s: %s", tentativa, tentativas, url, erro)
            if tentativa < tentativas:
                time.sleep(2 * tentativa)
    raise RuntimeError(f"Não foi possível baixar {url} após {tentativas} tentativas")


def nome_local(caminho_remoto: str) -> str:
    """Nome do arquivo em data/raw: 'dsan/2026/10-diesel-gnv.csv' -> '2026-10-diesel-gnv.csv'.

    Os mensais ganham o ano na frente para não colidir entre anos diferentes.
    """
    partes = caminho_remoto.split("/")
    if partes[0] == "dsan":
        return f"{partes[1]}-{partes[2]}"
    return partes[-1]


def main() -> None:
    """Baixa os arquivos da ANP (pula os que já existem) e a lista de municípios do IBGE."""
    configurar_log()
    for caminho_remoto in ARQUIVOS_SEMESTRAIS + ARQUIVOS_MENSAIS:
        destino = DIR_RAW / nome_local(caminho_remoto)
        if destino.exists():
            logger.info("Já existe, pulando: %s", destino.name)
            continue
        baixar_arquivo(f"{URL_BASE_ANP}/{caminho_remoto}", destino)
    baixar_arquivo(URL_IBGE_MUNICIPIOS, ARQ_IBGE_MUNICIPIOS)


if __name__ == "__main__":
    main()
