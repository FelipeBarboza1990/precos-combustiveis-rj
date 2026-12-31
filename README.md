# Preços de combustíveis no RJ

[![Testes](https://github.com/FelipeBarboza1990/precos-combustiveis-rj/actions/workflows/tests.yml/badge.svg)](https://github.com/FelipeBarboza1990/precos-combustiveis-rj/actions/workflows/tests.yml)

Pipeline de dados que baixa o levantamento semanal de preços da ANP (Agência Nacional do Petróleo), fica só com os postos do estado do Rio de Janeiro, limpa os dados, carrega em SQLite e responde perguntas sobre gasolina, etanol e diesel S10 de jan/2024 a nov/2026, com um recorte para Nova Iguaçu e a Baixada Fluminense.

**Problema.** A ANP publica os preços de cada posto pesquisado no país, coleta por coleta, em arquivos semestrais (ZIP) e mensais (CSV) com nomes que mudam de um mês para o outro. Os preços vêm com vírgula decimal, o CNPJ aparece com e sem pontuação dependendo do arquivo, o município vem em maiúsculas e sem acento, e um dos arquivos termina com 9.114 linhas vazias. Do jeito que vem, não dá para responder perguntas simples, como "a gasolina na Baixada é mais barata que na capital?" ou "em quantas semanas valeu a pena abastecer com etanol?". Este projeto transforma esses arquivos em um banco consultável e em respostas com números.

![Preço médio por litro no estado do RJ, jan/2024 a nov/2026](docs/01_evolucao_precos_rj.png)

## Stack

- Python 3.12: pandas (leitura e limpeza), requests (download), matplotlib (gráficos)
- SQLite como banco local (`sql/schema.sql`)
- SQL: JOIN, GROUP BY, CTE, `UNION ALL`, `CASE` dentro de agregação, window functions (`LAG`, `RANK`, `SUM() OVER ()`)
- pytest para os testes

## Fonte dos dados

| Dado | Origem | Link exato |
|---|---|---|
| Página com todos os arquivos | ANP, Série Histórica de Preços de Combustíveis e de GLP | https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis |
| Preços por posto, jan/2024 a jun/2026 (5 arquivos semestrais de combustíveis automotivos) | ANP | `https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsas/ca/ca-AAAA-SS.zip`, de `ca-2024-01.zip` a `ca-2026-01.zip` |
| Preços por posto, jul a nov/2026 (10 arquivos mensais: gasolina/etanol e diesel/GNV) | ANP | `https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsan/2026/...`; a lista completa está em `src/config.py` (`ARQUIVOS_MENSAIS`) |
| Código e nome oficial dos 92 municípios do RJ | IBGE, API de localidades | https://servicodados.ibge.gov.br/api/v1/localidades/estados/33/municipios |

Data da coleta: 23/12/2026. Os arquivos da ANP somam cerca de 115 MB e ficam fora do Git (`data/raw/` está no `.gitignore`); `python -m src.extract` baixa tudo de novo. O servidor da ANP responde 403 para clientes sem User-Agent de navegador, por isso o `src/extract.py` envia um.

O que entra na análise: postos do RJ, produtos gasolina comum, etanol hidratado e diesel S10. Ficam de fora gasolina aditivada, diesel S500 e GNV. No total, 122.103 coletas de 964 postos.

**Baixada Fluminense:** a lista de 13 municípios é a mesma do ISP-RJ (em `src/config.py`). A pesquisa da ANP não cobre todos: aparecem Belford Roxo, Duque de Caxias, Itaguaí, Magé, Nilópolis, Nova Iguaçu e São João de Meriti, sendo que Itaguaí e Magé só até jun/2024.

## Arquitetura

```mermaid
flowchart LR
    A[ANP<br>5 ZIPs semestrais<br>10 CSVs mensais] --> E[extract.py]
    B[IBGE<br>municípios do RJ] --> E
    E --> R[(data/raw)]
    R --> T[transform.py<br>filtro RJ e produtos,<br>vírgula decimal, datas,<br>CNPJ, nomes]
    T --> P[(data/processed<br>dim_municipio.csv<br>fato_precos.csv)]
    P --> L[load.py<br>schema.sql]
    L --> D[(SQLite<br>combustiveis_rj.db)]
    D --> Q[analises.py<br>analises.sql<br>paridade.py]
    Q --> C[reports/q01..q13.csv]
    C --> G[graficos.py]
    G --> I[docs/*.png]
```

Tabelas (`sql/schema.sql`):

- `fato_precos`: uma linha por posto, produto e dia de coleta (`data`, `semana`, `id_municipio`, `cnpj`, `revenda`, `produto`, `preco`, `bandeira`, `bandeira_branca`), 122.103 linhas. Chave primária `(cnpj, produto, data)`: a mesma coleta não entra duas vezes.
- `dim_municipio`: os 32 municípios que aparecem na pesquisa, com código IBGE, nome oficial com acento e recorte (Capital, Baixada Fluminense ou Demais municípios).

Limpeza (`src/transform.py`):

- preço `"6,79"` vira `6.79`; texto fora do formato gera erro em vez de virar vazio;
- data `"02/11/2026"` vira data; a coluna `semana` guarda a segunda-feira da semana da coleta;
- CNPJ fica só com dígitos (`" 06.003.183/0001-85"` e `"06003183000185"` são o mesmo posto);
- município: `"NOVA IGUACU"` e `"Nova Iguaçu"` geram a mesma chave (sem acento, maiúscula); o nome final e o código vêm do IBGE, e o pipeline para com erro se algum município da ANP não for encontrado;
- linhas totalmente vazias são descartadas, e o pipeline para se a mesma coleta aparecer em dois arquivos.

## Perguntas e resultados

Cada consulta está em `sql/analises.sql` e o resultado completo em `reports/`. "Últimos 12 meses" = dez/2025 a nov/2026. Os preços são médias simples das coletas da ANP, em R$ por litro.

**1. Como evoluiu o preço no estado?** (`q01_evolucao_mensal_rj.csv`, `q02_variacao_anual_rj.csv`)
De jan/2024 a nov/2026, a gasolina foi de R$ 5,66 para R$ 6,64 (+17,4%), o etanol de R$ 4,00 para R$ 4,91 (+22,8%) e o diesel S10 de R$ 6,09 para R$ 7,19 (+18,0%). O maior salto foi entre fev e abr/2026: o diesel S10 passou de R$ 6,27 para R$ 7,37 e a gasolina de R$ 6,28 para R$ 6,79. Na média anual, a gasolina subiu 4,1% em 2025 (R$ 6,145) e 7,5% em 2026 até novembro (R$ 6,606).

**2. Nova Iguaçu e a Baixada pagam mais ou menos que a capital?** (`q03_recortes_mensal.csv`, `q04_recortes_12m.csv`)
Menos. Nos últimos 12 meses, a gasolina custou em média R$ 6,34 em Nova Iguaçu e na Baixada, contra R$ 6,42 na capital (-1,2% e -1,3%), e R$ 6,69 nos demais municípios (+4,1% sobre a capital). Em todos os 34 meses com coleta em Nova Iguaçu (a ANP não pesquisou a cidade em ago/2026), a gasolina de lá ficou abaixo da capital, em média R$ 0,095 por litro. No etanol e no diesel S10 a diferença é pequena: -0,1% e -0,3%.

![Gasolina: Nova Iguaçu e Baixada x capital](docs/02_nova_iguacu_baixada_capital.png)

**3. Quais os municípios mais baratos e mais caros?** (`q05_ranking_municipios_12m.csv`)
Entram os 27 municípios com coleta de gasolina em pelo menos 10 dos últimos 12 meses. Os quatro mais baratos na gasolina são da Baixada: São João de Meriti (R$ 6,29), Belford Roxo (R$ 6,31), Nilópolis (R$ 6,34) e Nova Iguaçu (R$ 6,34). Os mais caros são Petrópolis (R$ 7,11) e Angra dos Reis (R$ 7,05): em Petrópolis, a gasolina custou 13,0% a mais que em São João de Meriti. No etanol, o mais barato é Nilópolis (R$ 4,72) e o mais caro Angra dos Reis (R$ 5,55); no diesel S10, São João de Meriti (R$ 6,61) e Angra dos Reis (R$ 7,66).

![Ranking de municípios na gasolina](docs/03_ranking_municipios_gasolina.png)

**4. Quanto o preço varia entre postos da mesma cidade?** (`q06_dispersao_postos_12m.csv`)
Para cada cidade e semana com 5 postos ou mais pesquisados, a consulta calcula a diferença entre o posto mais barato e o mais caro, e depois tira a média das semanas. Na capital, com 82 postos pesquisados por semana em média, a diferença média foi de R$ 1,74 por litro de gasolina (27,3% do preço médio). Em Nova Iguaçu, com 14 postos por semana, foi de R$ 0,47 (7,4%). A menor foi em Petrópolis, R$ 0,16 (2,3%), justamente o município mais caro. Quanto mais postos a ANP pesquisa em uma cidade, maior tende a ser a diferença, por isso a capital não é comparável às outras cidades nesse ponto.

**5. Em quantas semanas o etanol compensou?** (`q07_etanol_gasolina_semanal_rj.csv`, `q11`, `q12`, `q13`)
A regra prática: o etanol compensa quando custa até 70% da gasolina. Na média semanal do estado, isso não aconteceu em nenhuma das 153 semanas, de jan/2024 a nov/2026. O ponto mais próximo foi a semana de 05/02/2024 (70,3%); o mais distante, a de 02/03/2026 (80,3%). Nos últimos 12 meses, olhando posto por posto (etanol e gasolina coletados no mesmo posto e no mesmo dia), o etanol compensou em 1.360 de 13.809 coletas (9,8%): 7,1% na capital e 4,2% em Nova Iguaçu. Na média semanal por município, Santo Antônio de Pádua teve 13 de 53 semanas (24,5%) com etanol compensando; Nova Iguaçu e a capital, nenhuma.

![Razão etanol/gasolina semana a semana](docs/04_paridade_etanol_gasolina.png)

**6. Posto de bandeira cobra mais que bandeira branca?** (`q09_bandeira_vs_branca_12m.csv`, `q10_gasolina_por_bandeira_12m.csv`)
Para não comparar cidades e semanas diferentes, a consulta calcula a diferença dentro do mesmo município e da mesma semana e depois tira a média desses pares. Nos últimos 12 meses, a gasolina em posto com bandeira custou R$ 0,057 a mais que em bandeira branca (mais cara em 70,1% dos 1.208 pares município-semana). No etanol a diferença foi maior, R$ 0,16 (86,4% dos pares). No diesel S10 não houve diferença: R$ -0,019, com a bandeira mais cara em 49,4% dos pares. Por bandeira, a gasolina média foi R$ 6,62 na Vibra, R$ 6,60 na Ipiranga, R$ 6,54 na bandeira branca e R$ 6,53 na Raízen e na Ale.

## Principais insights

1. **Combustível no RJ ficou de 17% a 23% mais caro em menos de três anos**, e mais da metade da alta da gasolina (R$ 0,51 dos R$ 0,98) aconteceu entre fev e abr/2026.
2. **A Baixada é a região mais barata para abastecer gasolina no estado.** Os quatro municípios mais baratos são da Baixada, e Nova Iguaçu ficou abaixo da capital em todos os meses com coleta.
3. **Pesquisar preço vale mais do que escolher a cidade.** Na capital, a diferença média entre o posto mais barato e o mais caro na mesma semana (R$ 1,74) é maior que a diferença entre o município mais barato e o mais caro do estado (R$ 0,82).
4. **Pela média do estado, o etanol não compensou em nenhuma semana.** Ele só compensou em postos específicos (9,8% das coletas nos últimos 12 meses), então a conta tem que ser feita na bomba, não pela média.
5. **A diferença entre bandeira e bandeira branca é pequena na gasolina (R$ 0,06) e no diesel (nenhuma)**, e maior no etanol (R$ 0,16).

## Como executar

Pré-requisito: Python 3.12.

```bash
git clone https://github.com/FelipeBarboza1990/precos-combustiveis-rj.git
cd precos-combustiveis-rj
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# pipeline completo: baixa (cerca de 115 MB), transforma, carrega, analisa e gera os gráficos
python -m src.pipeline

# ou etapa por etapa
python -m src.extract
python -m src.transform
python -m src.load
python -m src.analises
python -m src.graficos

# testes
pytest
```

O extract pula os arquivos que já estão em `data/raw/`; para refazer tudo sem acessar a internet: `python -m src.pipeline --sem-download`. Quem usa [uv](https://docs.astral.sh/uv/) pode rodar `uv sync` e trocar `python` por `uv run python` (o `pyproject.toml` tem as mesmas versões do `requirements.txt`).

Para incluir um mês novo, basta acrescentar os dois arquivos mensais em `ARQUIVOS_MENSAIS` (`src/config.py`) com o caminho que aparece na página da ANP.

## Estrutura

```
precos-combustiveis-rj/
├── data/
│   └── raw/                  # arquivos baixados (ANP e IBGE), fora do Git
├── docs/                     # gráficos PNG gerados por src/graficos.py
├── reports/                  # resultado de cada consulta (q01..q13)
├── sql/
│   ├── schema.sql            # tabelas fato_precos e dim_municipio
│   └── analises.sql          # consultas das perguntas
├── src/
│   ├── config.py             # caminhos, arquivos da ANP, produtos, lista da Baixada
│   ├── extract.py            # download
│   ├── transform.py          # leitura e limpeza
│   ├── load.py               # carga no SQLite
│   ├── analises.py           # executa analises.sql e salva reports/
│   ├── paridade.py           # regra dos 70% (etanol x gasolina)
│   ├── graficos.py           # gera os PNG de docs/
│   └── pipeline.py           # roda tudo em ordem
└── tests/                    # pytest, sem rede
```

## Testes

`pytest` roda 29 testes, sem acesso à rede:

- `tests/test_transform.py`: leitura do CSV com BOM e `;` (inclusive com `;` dentro de aspas) e do ZIP semestral, vírgula decimal, rejeição de preço e data fora do formato, segunda-feira da semana, CNPJ com e sem pontuação, filtro de UF e produto, remoção de coleta repetida, junção com o IBGE por nome sem acento e erro quando um município não é encontrado.
- `tests/test_paridade.py`: regra dos 70% no limite (inclusive 4,20 / 6,00, que dá 0,7000000000000001 em ponto flutuante), semanas sem um dos preços e resumo por grupo.
- `tests/test_sql.py`: banco SQLite em memória com 3 municípios e preços conhecidos; confere a diferença para a capital, o filtro dos últimos 12 meses, o mínimo de meses do ranking, a dispersão só com semanas de 5 postos, a diferença pareada de bandeira, a junção etanol x gasolina por posto e que carregar duas vezes não duplica linhas.

## Limitações

- **A amostra da ANP muda com o tempo.** A pesquisa cobria 32 municípios do RJ em jan/2024 e 27 em nov/2026 (Itaguaí, Magé, Teresópolis, Sapucaia e São Francisco de Itabapoana saíram depois de jun/2024). A média do estado mistura essa mudança com a variação de preço; na capital, que está em todos os meses, a gasolina subiu 18,3% no período, perto dos 17,4% do estado.
- **Não é o preço de todos os postos.** A ANP pesquisa uma amostra de postos por semana; municípios pequenos têm poucos postos por semana.
- **Médias simples.** Cada coleta pesa igual; a ANP não informa o volume vendido por posto.
- **A regra dos 70% é uma aproximação.** O rendimento real do etanol depende do carro e do uso.
- **Os arquivos mensais de 2026 têm nomes sem padrão.** Por isso a lista fica escrita em `src/config.py` e precisa ser atualizada a cada mês novo.

## Autor

**Felipe Barboza** · [LinkedIn](https://www.linkedin.com/in/felipe-barboza) · [GitHub](https://github.com/FelipeBarboza1990)

Licença MIT.
