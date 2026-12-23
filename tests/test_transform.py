"""Testes da leitura e da limpeza dos arquivos da ANP."""

import json
import zipfile

import pandas as pd
import pytest

from src.transform import (
    chave_nome,
    classificar_recorte,
    converter_data,
    converter_preco,
    inicio_da_semana,
    ler_arquivo_anp,
    ler_municipios_ibge,
    limpar_cnpj,
    limpar_precos,
    montar_dim_municipio,
    montar_fato,
)

CABECALHO = (
    "Regiao - Sigla;Estado - Sigla;Municipio;Revenda;CNPJ da Revenda;Nome da Rua;Numero Rua;"
    "Complemento;Bairro;Cep;Produto;Data da Coleta;Valor de Venda;Valor de Compra;"
    "Unidade de Medida;Bandeira"
)
# Recorte no formato real da ANP: o complemento da 2ª linha tem ';' entre aspas.
LINHAS = [
    "SE;RJ;NOVA IGUACU;POSTO A LTDA; 06.003.183/0001-85;RUA X;10;;CENTRO;26000-000;"
    "GASOLINA;02/11/2026;6,29;;R$ / litro;BRANCA",
    'SE;RJ;NOVA IGUACU;POSTO A LTDA; 06.003.183/0001-85;RUA X;10;"LOJA 1; FUNDOS";CENTRO;'
    "26000-000;ETANOL;02/11/2026;4,39;;R$ / litro;BRANCA",
]


def texto_csv() -> str:
    return "\n".join([CABECALHO, *LINHAS]) + "\n"


def base_bruta() -> pd.DataFrame:
    """Linhas já lidas (tudo texto), com casos que a limpeza precisa tratar."""
    return pd.DataFrame(
        {
            "uf": ["RJ", "RJ", "RJ", "SP", "RJ", "RJ", None],
            "municipio_anp": ["NOVA IGUACU", "RIO DE JANEIRO", "RIO DE JANEIRO", "SAO PAULO",
                              "NOVA IGUACU", "NOVA IGUACU", None],
            "revenda": ["POSTO A ", "POSTO B", "POSTO B", "POSTO C", "POSTO A", "POSTO A", None],
            "cnpj": [" 06.003.183/0001-85", "11222333000144", "11222333000144", "99888777000166",
                     "06003183000185", "06003183000185", None],
            "produto_anp": ["GASOLINA", "DIESEL S10", "GNV", "GASOLINA", "GASOLINA ADITIVADA",
                            "GASOLINA", None],
            "data": ["07/11/2026", "02/11/2026", "02/11/2026", "02/11/2026", "07/11/2026",
                     "07/11/2026", None],
            "preco": ["6,29", "7,19", "4,99", "6,09", "6,49", "6,29", None],
            "bandeira": ["BRANCA", " vibra", "VIBRA", "RAIZEN", "BRANCA", "BRANCA", None],
        }
    )


def test_ler_arquivo_anp_le_csv_com_bom_e_ponto_e_virgula(tmp_path):
    caminho = tmp_path / "mensal.csv"
    caminho.write_text(texto_csv(), encoding="utf-8-sig")

    base = ler_arquivo_anp(caminho)

    assert base.columns.tolist() == ["uf", "municipio_anp", "revenda", "cnpj", "produto_anp",
                                     "data", "preco", "bandeira"]
    assert len(base) == 2
    assert base.loc[1, "produto_anp"] == "ETANOL"  # o ';' entre aspas não quebrou a linha
    assert base.loc[0, "preco"] == "6,29"  # tudo fica como texto até a limpeza


def test_ler_arquivo_anp_abre_zip_semestral(tmp_path):
    caminho = tmp_path / "ca-2026-01.zip"
    with zipfile.ZipFile(caminho, "w") as arquivo_zip:
        arquivo_zip.writestr("Preços semestrais.csv", texto_csv().encode("utf-8-sig"))

    base = ler_arquivo_anp(caminho)

    assert base["municipio_anp"].tolist() == ["NOVA IGUACU", "NOVA IGUACU"]


def test_converter_preco_troca_virgula_decimal():
    precos = converter_preco(pd.Series(["6,79", " 7,1 ", "4,999"]))

    assert precos.tolist() == [6.79, 7.1, 4.999]


def test_converter_preco_rejeita_texto_invalido():
    with pytest.raises(ValueError):
        converter_preco(pd.Series(["R$ 6,79"]))


def test_converter_data_le_dia_mes_ano():
    datas = converter_data(pd.Series(["02/11/2026", "31/01/2024"]))

    assert datas.tolist() == [pd.Timestamp("2026-11-02"), pd.Timestamp("2024-01-31")]


def test_converter_data_rejeita_formato_americano():
    with pytest.raises(ValueError):
        converter_data(pd.Series(["2026-11-02"]))


def test_inicio_da_semana_volta_para_segunda_feira():
    datas = pd.Series(pd.to_datetime(["2026-11-02", "2026-11-07", "2026-11-08"]))  # seg, sáb, dom

    semanas = inicio_da_semana(datas)

    assert semanas.tolist() == [pd.Timestamp("2026-11-02")] * 3


def test_chave_nome_ignora_acento_maiuscula_e_espaco():
    assert chave_nome(" Nova  Iguaçu") == chave_nome("NOVA IGUACU") == "NOVA IGUACU"


def test_limpar_cnpj_iguala_formatos_dos_arquivos():
    cnpjs = limpar_cnpj(pd.Series([" 06.003.183/0001-85", "06003183000185"]))

    assert cnpjs.tolist() == ["06003183000185", "06003183000185"]


def test_limpar_precos_filtra_rj_e_produtos_e_converte_tipos():
    limpa = limpar_precos(base_bruta())

    # Saem: SP, GNV, gasolina aditivada, a linha vazia e a coleta repetida do posto A.
    assert len(limpa) == 2
    assert sorted(limpa["produto"]) == ["diesel_s10", "gasolina"]
    gasolina = limpa[limpa["produto"] == "gasolina"].iloc[0]
    assert gasolina["preco"] == 6.29
    assert gasolina["cnpj"] == "06003183000185"
    assert gasolina["semana"] == pd.Timestamp("2026-11-02")
    assert gasolina["chave_municipio"] == "NOVA IGUACU"
    assert bool(gasolina["bandeira_branca"]) is True
    diesel = limpa[limpa["produto"] == "diesel_s10"].iloc[0]
    assert diesel["bandeira"] == "VIBRA"
    assert bool(diesel["bandeira_branca"]) is False


def test_limpar_precos_rejeita_preco_zero():
    base = base_bruta()
    base.loc[0, "preco"] = "0,00"

    with pytest.raises(ValueError, match="zero"):
        limpar_precos(base)


def municipios_ibge() -> pd.DataFrame:
    return pd.DataFrame(
        {"id_municipio": [3303500, 3304557, 3300100],
         "nome": ["Nova Iguaçu", "Rio de Janeiro", "Angra dos Reis"]}
    )


def test_ler_municipios_ibge_le_codigo_e_nome(tmp_path):
    caminho = tmp_path / "municipios.json"
    registros = [{"id": 3303500, "nome": "Nova Iguaçu", "microrregiao": {}}]
    caminho.write_text(json.dumps(registros, ensure_ascii=False), encoding="utf-8")

    ibge = ler_municipios_ibge(caminho)

    assert ibge.to_dict("records") == [{"id_municipio": 3303500, "nome": "Nova Iguaçu"}]


def test_classificar_recorte():
    assert classificar_recorte("Rio de Janeiro") == "Capital"
    assert classificar_recorte("SAO JOAO DE MERITI") == "Baixada Fluminense"
    assert classificar_recorte("Niterói") == "Demais municípios"


def test_montar_dim_municipio_usa_nome_oficial_com_acento():
    precos = limpar_precos(base_bruta())

    dim = montar_dim_municipio(precos, municipios_ibge())

    assert dim["nome"].tolist() == ["Nova Iguaçu", "Rio de Janeiro"]
    assert dim["recorte"].tolist() == ["Baixada Fluminense", "Capital"]
    assert dim["id_municipio"].tolist() == [3303500, 3304557]


def test_montar_dim_municipio_falha_se_municipio_nao_existe_no_ibge():
    precos = limpar_precos(base_bruta())
    ibge = municipios_ibge()[lambda tabela: tabela["nome"] != "Rio de Janeiro"]

    with pytest.raises(ValueError, match="RIO DE JANEIRO"):
        montar_dim_municipio(precos, ibge)


def test_montar_fato_troca_nome_pelo_codigo_ibge():
    precos = limpar_precos(base_bruta())
    dim = montar_dim_municipio(precos, municipios_ibge())

    fato = montar_fato(precos, dim)

    assert set(fato["id_municipio"]) == {3303500, 3304557}
    assert fato["data"].tolist() == ["2026-11-02", "2026-11-07"]
    assert set(fato["bandeira_branca"]) == {0, 1}
