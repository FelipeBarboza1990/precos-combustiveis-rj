"""Testes da carga e das consultas de sql/analises.sql em um SQLite em memória."""

import pandas as pd
import pytest

from src.analises import ler_consultas
from src.load import carregar_tabelas, conectar
from src.paridade import adicionar_paridade

# 26 segundas-feiras, de 14 em 14 dias: dez/2025 a nov/2026 (12 meses).
SEMANAS = pd.date_range("2025-12-01", periods=26, freq="14D").strftime("%Y-%m-%d")

# Rio (capital): 5 postos de gasolina, 2 bandeira branca e 3 com bandeira.
POSTOS_RIO = [("R1", 6.00, "BRANCA"), ("R2", 6.10, "BRANCA"), ("R3", 6.20, "VIBRA"),
              ("R4", 6.30, "VIBRA"), ("R5", 6.40, "RAIZEN")]
# Nova Iguaçu: 2 postos com gasolina e etanol.
# N1: 4,00 / 5,90 = 0,678 (etanol compensa); N2: 4,40 / 6,10 = 0,721 (não compensa).
POSTOS_NI = [("N1", 5.90, 4.00, "BRANCA"), ("N2", 6.10, 4.40, "IPIRANGA")]

RIO, NOVA_IGUACU, ANGRA = 3304557, 3303500, 3300100


def tabelas_fixture() -> dict[str, pd.DataFrame]:
    """Monta as duas tabelas com preços pequenos e conhecidos."""
    dim_municipio = pd.DataFrame(
        {
            "id_municipio": [RIO, NOVA_IGUACU, ANGRA],
            "nome": ["Rio de Janeiro", "Nova Iguaçu", "Angra dos Reis"],
            "recorte": ["Capital", "Baixada Fluminense", "Demais municípios"],
        }
    )
    linhas = []
    for semana in SEMANAS:
        for cnpj, gasolina, bandeira in POSTOS_RIO:
            linhas.append((semana, RIO, cnpj, "gasolina", gasolina, bandeira))
        for cnpj, gasolina, etanol, bandeira in POSTOS_NI:
            linhas.append((semana, NOVA_IGUACU, cnpj, "gasolina", gasolina, bandeira))
            linhas.append((semana, NOVA_IGUACU, cnpj, "etanol", etanol, bandeira))
    # Angra só aparece em um mês: fica fora do ranking (mínimo de 10 meses).
    linhas.append((SEMANAS[-1], ANGRA, "A1", "gasolina", 7.00, "BRANCA"))
    # Coleta antiga e cara no Rio: não pode entrar nas análises dos últimos 12 meses.
    linhas.append(("2025-01-06", RIO, "R3", "gasolina", 9.99, "VIBRA"))

    fato = pd.DataFrame(linhas, columns=["data", "id_municipio", "cnpj", "produto", "preco", "bandeira"])
    fato["semana"] = fato["data"]
    fato["revenda"] = "POSTO " + fato["cnpj"]
    fato["bandeira_branca"] = (fato["bandeira"] == "BRANCA").astype(int)
    return {"dim_municipio": dim_municipio, "fato_precos": fato}


@pytest.fixture
def conexao():
    """Banco em memória já carregado com a fixture."""
    banco = conectar(":memory:")
    carregar_tabelas(banco, tabelas_fixture())
    yield banco
    banco.close()


@pytest.fixture(scope="module")
def consultas() -> dict[str, str]:
    return ler_consultas()


def consultar(conexao, consultas, nome: str) -> pd.DataFrame:
    return pd.read_sql_query(consultas[nome], conexao)


def test_recortes_12m_compara_com_a_capital_sem_coleta_antiga(conexao, consultas):
    resultado = consultar(conexao, consultas, "q04_recortes_12m")
    gasolina = resultado[resultado["produto"] == "gasolina"].set_index("recorte")

    assert gasolina.loc["Capital", "preco_medio"] == pytest.approx(6.20)  # sem o 9,99 de 2025
    assert gasolina.loc["Nova Iguaçu", "preco_medio"] == pytest.approx(6.00)
    assert gasolina.loc["Nova Iguaçu", "diferenca_capital"] == pytest.approx(-0.20)
    assert gasolina.loc["Nova Iguaçu", "diferenca_capital_pct"] == pytest.approx(-3.2)
    assert gasolina.loc["Estado do RJ", "coletas"] == 26 * 7 + 1


def test_ranking_exclui_municipio_com_poucos_meses(conexao, consultas):
    resultado = consultar(conexao, consultas, "q05_ranking_municipios_12m")

    assert resultado["nome"].tolist() == ["Nova Iguaçu", "Rio de Janeiro"]
    assert resultado["posicao_gasolina"].tolist() == [1, 2]
    assert resultado["meses_com_gasolina"].tolist() == [12, 12]


def test_dispersao_usa_so_semanas_com_5_postos(conexao, consultas):
    resultado = consultar(conexao, consultas, "q06_dispersao_postos_12m")

    assert resultado["nome"].tolist() == ["Rio de Janeiro"]  # Nova Iguaçu tem só 2 postos
    linha = resultado.iloc[0]
    assert linha["semanas"] == 26
    assert linha["diferenca_media"] == pytest.approx(0.40)
    assert linha["diferenca_media_pct"] == pytest.approx(6.5)  # 0,40 / 6,20


def test_bandeira_vs_branca_compara_mesmo_municipio_e_semana(conexao, consultas):
    resultado = consultar(conexao, consultas, "q09_bandeira_vs_branca_12m").set_index("produto")
    gasolina = resultado.loc["gasolina"]

    # Rio: 6,30 - 6,05 = 0,25; Nova Iguaçu: 6,10 - 5,90 = 0,20; média dos pares = 0,225.
    assert gasolina["diferenca_pareada"] == pytest.approx(0.225)
    # Média simples: 6,25 com bandeira; branca = (78 coletas de 6,00 em média + Angra 7,00) / 79.
    assert gasolina["diferenca_simples"] == pytest.approx(0.237)
    assert gasolina["pares_municipio_semana"] == 52
    assert gasolina["pct_pares_bandeira_mais_cara"] == 100


def test_paridade_por_posto_junta_etanol_e_gasolina_do_mesmo_dia(conexao, consultas):
    pares = consultar(conexao, consultas, "q13_etanol_gasolina_postos_12m")

    postos = adicionar_paridade(pares)

    assert len(postos) == 52  # 2 postos x 26 semanas; postos sem etanol ficam de fora
    compensa = postos.groupby("cnpj")["etanol_compensa"].all()
    assert compensa.to_dict() == {"N1": True, "N2": False}


def test_carga_repetida_nao_duplica_linhas(conexao):
    carregar_tabelas(conexao, tabelas_fixture())

    total = conexao.execute("SELECT COUNT(*) FROM fato_precos").fetchone()[0]
    assert total == 26 * 9 + 2
