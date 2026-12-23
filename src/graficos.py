"""Gráficos: lê os resultados das análises em reports/ e salva PNGs em docs/."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # gera arquivos sem abrir janela

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

from src.config import CAPITAL, DIR_DOCS, DIR_REPORTS, LIMITE_PARIDADE, configurar_log

logger = logging.getLogger(__name__)

FONTE = "Fonte: ANP, Série Histórica de Preços de Combustíveis (levantamento semanal por posto)."
COR_PRINCIPAL = "#1f4e79"
COR_DESTAQUE = "#c0392b"
COR_VERDE = "#2e7d32"
COR_NEUTRA = "#9e9e9e"
NOMES_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def formatar_numero(valor: float, casas: int = 2) -> str:
    """Formata no padrão brasileiro: 6,42 ou 1.234,5."""
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def mes_ano(data: pd.Timestamp) -> str:
    """Formata a data como 'nov/2026'."""
    return f"{NOMES_MESES[data.month - 1]}/{data.year}"


def ler_report(nome: str) -> pd.DataFrame:
    """Lê um CSV de reports/, avisando qual script rodar se ele não existir."""
    caminho = DIR_REPORTS / f"{nome}.csv"
    if not caminho.exists():
        raise FileNotFoundError(f"{caminho} não existe. Rode antes: python -m src.analises")
    return pd.read_csv(caminho)


def formatar_eixo_reais(eixo: plt.Axes, eixo_y: bool = True) -> None:
    """Rótulos do eixo no formato R$ 6,50."""
    formatador = FuncFormatter(lambda valor, _: f"R$ {formatar_numero(valor)}")
    (eixo.yaxis if eixo_y else eixo.xaxis).set_major_formatter(formatador)


def formatar_eixo_meses(eixo: plt.Axes) -> None:
    """Marca o eixo de datas a cada 3 meses, no formato 'jan/2025'."""
    eixo.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
    eixo.xaxis.set_major_formatter(FuncFormatter(lambda valor, _: mes_ano(mdates.num2date(valor))))
    eixo.tick_params(axis="x", labelsize=9)


def salvar(figura: plt.Figure, nome: str) -> Path:
    """Adiciona a fonte no rodapé, salva o PNG em docs/ e fecha a figura."""
    figura.text(0.01, 0.01, FONTE, fontsize=8, color="#555555")
    DIR_DOCS.mkdir(parents=True, exist_ok=True)
    caminho = DIR_DOCS / f"{nome}.png"
    figura.savefig(caminho, dpi=150, bbox_inches="tight")
    plt.close(figura)
    logger.info("Gráfico salvo: %s", caminho.name)
    return caminho


def grafico_evolucao(mensal: pd.DataFrame) -> Path:
    """Preço médio mensal de gasolina, etanol e diesel S10 no estado."""
    datas = pd.to_datetime(mensal["mes"])
    series = [
        ("diesel_s10", "Diesel S10", "#6d4c41"),
        ("gasolina", "Gasolina comum", COR_PRINCIPAL),
        ("etanol", "Etanol", COR_VERDE),
    ]
    figura, eixo = plt.subplots(figsize=(11, 5.5))
    for coluna, rotulo, cor in series:
        eixo.plot(datas, mensal[coluna], color=cor, linewidth=2.2, label=rotulo)
        inicio, fim = mensal[coluna].iloc[0], mensal[coluna].iloc[-1]
        eixo.annotate(f"R$ {formatar_numero(fim)} ({formatar_numero(100 * (fim / inicio - 1), 1)}%)",
                      (datas.iloc[-1], fim), xytext=(6, 0), textcoords="offset points",
                      va="center", fontsize=9, color=cor)
    eixo.set_title(
        f"Preço médio por litro no estado do RJ, {mes_ano(datas.min())} a {mes_ano(datas.max())}",
        fontsize=14, loc="left",
    )
    eixo.set_ylabel("Preço médio de venda (R$/litro)")
    formatar_eixo_reais(eixo)
    formatar_eixo_meses(eixo)
    eixo.set_xlim(right=datas.max() + pd.Timedelta(days=150))
    eixo.grid(axis="y", alpha=0.3)
    eixo.legend(frameon=False, loc="upper left")
    eixo.spines[["top", "right"]].set_visible(False)
    figura.text(0.01, 0.04, "Entre parênteses: variação contra o primeiro mês da série.",
                fontsize=8, color="#555555")
    return salvar(figura, "01_evolucao_precos_rj")


def grafico_recortes(recortes: pd.DataFrame) -> Path:
    """Gasolina mês a mês: Nova Iguaçu, Baixada Fluminense, capital e estado."""
    estilos = {
        "Nova Iguaçu": (COR_DESTAQUE, 2.4, "-"),
        "Baixada Fluminense": ("#e59866", 2.0, "-"),
        "Capital": (COR_PRINCIPAL, 2.4, "-"),
        "Estado do RJ": (COR_NEUTRA, 1.6, "--"),
    }
    figura, eixo = plt.subplots(figsize=(11, 5.5))
    for recorte, (cor, largura, traco) in estilos.items():
        serie = recortes[recortes["recorte"] == recorte]
        rotulo = f"{CAPITAL} (capital)" if recorte == "Capital" else recorte
        eixo.plot(pd.to_datetime(serie["mes"]), serie["gasolina"], color=cor, linewidth=largura,
                  linestyle=traco, label=rotulo)
    eixo.set_title("Gasolina comum: Nova Iguaçu e Baixada x capital, preço médio mensal",
                   fontsize=14, loc="left")
    eixo.set_ylabel("Preço médio de venda (R$/litro)")
    formatar_eixo_reais(eixo)
    formatar_eixo_meses(eixo)
    eixo.grid(axis="y", alpha=0.3)
    eixo.legend(frameon=False, loc="upper left")
    eixo.spines[["top", "right"]].set_visible(False)
    return salvar(figura, "02_nova_iguacu_baixada_capital")


def grafico_ranking(ranking: pd.DataFrame, media_estado: float, periodo: str) -> Path:
    """Pontos: gasolina por município nos últimos 12 meses, do mais barato (topo) ao mais caro.

    Pontos em vez de barras porque o eixo não começa no zero: as diferenças são
    de centavos, e barras cortadas exagerariam a diferença visualmente.
    """
    ranking = ranking.sort_values("gasolina", ascending=False).reset_index(drop=True)
    cores_recorte = {"Baixada Fluminense": COR_DESTAQUE, "Capital": COR_PRINCIPAL}
    cores = [cores_recorte.get(recorte, COR_NEUTRA) for recorte in ranking["recorte"]]
    figura, eixo = plt.subplots(figsize=(10, 9))
    eixo.hlines(ranking.index, ranking["gasolina"].min() - 0.1, ranking["gasolina"],
                color="#dddddd", linewidth=1)
    eixo.scatter(ranking["gasolina"], ranking.index, color=cores, s=60, zorder=3)
    for posicao, valor in zip(ranking.index, ranking["gasolina"]):
        eixo.annotate(formatar_numero(valor), (valor, posicao), xytext=(7, 0),
                      textcoords="offset points", va="center", fontsize=8)
    eixo.set_yticks(ranking.index, ranking["nome"])
    eixo.axvline(media_estado, color="#333333", linewidth=0.8, linestyle="--")
    eixo.text(media_estado + 0.01, len(ranking) - 0.5,
              f"média do estado: R$ {formatar_numero(media_estado)}", fontsize=8)
    eixo.set_xlim(ranking["gasolina"].min() - 0.1, ranking["gasolina"].max() + 0.12)
    formatar_eixo_reais(eixo, eixo_y=False)
    eixo.set_title(f"Gasolina comum por município, {periodo}\n"
                   "(vermelho = Baixada Fluminense, azul = capital)", fontsize=13, loc="left")
    eixo.set_xlabel("Preço médio de venda (R$/litro)")
    eixo.spines[["top", "right"]].set_visible(False)
    return salvar(figura, "03_ranking_municipios_gasolina")


def grafico_paridade(semanal: pd.DataFrame) -> Path:
    """Razão etanol/gasolina semana a semana no estado, com a linha dos 70%."""
    datas = pd.to_datetime(semanal["semana"])
    figura, eixo = plt.subplots(figsize=(11, 5.5))
    eixo.plot(datas, 100 * semanal["razao"], color=COR_VERDE, linewidth=2, label="Etanol / gasolina")
    eixo.axhline(100 * LIMITE_PARIDADE, color=COR_DESTAQUE, linewidth=1.5, linestyle="--",
                 label="70%: abaixo desta linha o etanol compensa")
    compensa = int(semanal["etanol_compensa"].sum())
    eixo.set_title(
        f"Etanol x gasolina no RJ: o etanol compensou em {compensa} de {len(semanal)} semanas",
        fontsize=14, loc="left",
    )
    eixo.set_ylabel("Preço do etanol / preço da gasolina (%)")
    eixo.yaxis.set_major_formatter(FuncFormatter(lambda valor, _: f"{formatar_numero(valor, 0)}%"))
    formatar_eixo_meses(eixo)
    eixo.set_xlim(datas.min() - pd.Timedelta(days=10), datas.max() + pd.Timedelta(days=10))
    eixo.set_ylim(66, 82)
    eixo.grid(axis="y", alpha=0.3)
    eixo.legend(frameon=False, loc="upper left")
    eixo.spines[["top", "right"]].set_visible(False)
    figura.text(0.01, 0.04, "Média semanal de todos os postos pesquisados no estado.",
                fontsize=8, color="#555555")
    return salvar(figura, "04_paridade_etanol_gasolina")


def main() -> None:
    """Gera os quatro gráficos a partir de reports/."""
    configurar_log()
    plt.rcParams["font.family"] = "DejaVu Sans"
    recortes_12m = ler_report("q04_recortes_12m")
    media_gasolina = recortes_12m.loc[
        (recortes_12m["produto"] == "gasolina") & (recortes_12m["recorte"] == "Estado do RJ"),
        "preco_medio",
    ].iloc[0]
    mensal = ler_report("q01_evolucao_mensal_rj")
    ultimo_mes = pd.Timestamp(mensal["mes"].iloc[-1])
    periodo_12m = f"{mes_ano(ultimo_mes - pd.DateOffset(months=11))} a {mes_ano(ultimo_mes)}"

    grafico_evolucao(mensal)
    grafico_recortes(ler_report("q03_recortes_mensal"))
    grafico_ranking(ler_report("q05_ranking_municipios_12m"), media_gasolina, periodo_12m)
    grafico_paridade(ler_report("q07_etanol_gasolina_semanal_rj"))


if __name__ == "__main__":
    main()
