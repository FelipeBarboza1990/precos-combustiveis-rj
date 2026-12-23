"""Testes da regra dos 70% (etanol x gasolina)."""

import pandas as pd
import pytest

from src.paridade import adicionar_paridade, etanol_compensa, razao_etanol_gasolina, resumir_paridade


def test_razao_etanol_gasolina():
    razao = razao_etanol_gasolina(pd.Series([4.90]), pd.Series([7.00]))

    assert razao.iloc[0] == pytest.approx(0.70)


def test_etanol_compensa_ate_70_por_cento_inclusive():
    razoes = pd.Series([0.65, 0.70, 0.7001, 0.75])

    assert etanol_compensa(razoes).tolist() == [True, True, False, False]


def test_etanol_compensa_no_limite_mesmo_com_erro_de_ponto_flutuante():
    razao = razao_etanol_gasolina(pd.Series([4.20]), pd.Series([6.00]))

    assert razao.iloc[0] > 0.70  # 0.7000000000000001 em ponto flutuante
    assert etanol_compensa(razao).tolist() == [True]


def test_etanol_compensa_aceita_outro_limite():
    assert etanol_compensa(pd.Series([0.72]), limite=0.73).tolist() == [True]


def semanas_exemplo() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "semana": ["2025-12-29", "2026-01-05", "2026-01-12", "2026-01-19"],
            "etanol": [4.20, 4.50, None, 4.80],
            "gasolina": [6.00, 6.00, 6.10, 6.00],
        }
    )


def test_adicionar_paridade_descarta_semana_sem_um_dos_precos():
    semanal = adicionar_paridade(semanas_exemplo())

    assert semanal["semana"].tolist() == ["2025-12-29", "2026-01-05", "2026-01-19"]
    assert semanal["razao"].tolist() == pytest.approx([0.70, 0.75, 0.80])
    assert semanal["etanol_compensa"].tolist() == [True, False, False]


def test_resumir_paridade_conta_semanas_e_percentual():
    resumo = resumir_paridade(adicionar_paridade(semanas_exemplo()))

    linha = resumo.iloc[0]
    assert linha["recorte"] == "Todo o período"
    assert linha["semanas"] == 3
    assert linha["semanas_etanol_compensa"] == 1
    assert linha["pct_semanas_etanol_compensa"] == pytest.approx(100 / 3)
    assert linha["razao_minima"] == pytest.approx(0.70)


def test_resumir_paridade_por_grupo_e_unidade():
    semanal = adicionar_paridade(semanas_exemplo())
    semanal["ano"] = semanal["semana"].str[:4]

    resumo = resumir_paridade(semanal, "ano", unidade="coletas").set_index("ano")

    assert resumo.loc["2025", "coletas"] == 1
    assert resumo.loc["2025", "pct_coletas_etanol_compensa"] == 100
    assert resumo.loc["2026", "coletas_etanol_compensa"] == 0
