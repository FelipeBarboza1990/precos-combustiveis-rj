-- Perguntas sobre os preços de gasolina, etanol e diesel S10 no estado do RJ.
-- Escrito para SQLite. Cada consulta começa com uma linha "-- @nome_da_consulta",
-- usada por src/analises.py para salvar reports/<nome>.csv.
-- "Últimos 12 meses" = do 1º dia do 11º mês antes da última coleta até a última
-- coleta (com dados até nov/2026: dez/2025 a nov/2026).
-- Médias são simples, sobre as coletas da ANP (cada coleta = um posto em um dia).


-- @q01_evolucao_mensal_rj
-- Pergunta 1: Como evoluiu o preço médio de cada combustível no estado, mês a mês?
SELECT
    SUBSTR(data, 1, 7) AS mes,
    ROUND(AVG(CASE WHEN produto = 'gasolina' THEN preco END), 3) AS gasolina,
    ROUND(AVG(CASE WHEN produto = 'etanol' THEN preco END), 3) AS etanol,
    ROUND(AVG(CASE WHEN produto = 'diesel_s10' THEN preco END), 3) AS diesel_s10,
    COUNT(*) AS coletas,
    COUNT(DISTINCT id_municipio) AS municipios
FROM fato_precos
GROUP BY SUBSTR(data, 1, 7)
ORDER BY mes;


-- @q02_variacao_anual_rj
-- Pergunta 2: Quanto o preço médio de cada combustível mudou de um ano para o outro?
-- 2026 vai só até o último mês com dados (coluna meses).
WITH anual AS (
    SELECT
        SUBSTR(data, 1, 4) AS ano,
        produto,
        COUNT(DISTINCT SUBSTR(data, 1, 7)) AS meses,
        AVG(preco) AS preco_medio
    FROM fato_precos
    GROUP BY SUBSTR(data, 1, 4), produto
)
SELECT
    ano,
    produto,
    meses,
    ROUND(preco_medio, 3) AS preco_medio,
    ROUND(100.0 * (preco_medio / LAG(preco_medio) OVER (PARTITION BY produto ORDER BY ano) - 1), 1)
        AS variacao_pct
FROM anual
ORDER BY produto, ano;


-- @q03_recortes_mensal
-- Pergunta 3: Mês a mês, a gasolina em Nova Iguaçu e na Baixada custa mais ou menos
-- que na capital? (Nova Iguaçu também entra na média da Baixada.)
WITH coletas AS (
    SELECT f.data, f.preco, m.recorte, m.nome
    FROM fato_precos f
    JOIN dim_municipio m ON m.id_municipio = f.id_municipio
    WHERE f.produto = 'gasolina'
),
recortes AS (
    SELECT data, preco, recorte FROM coletas
    UNION ALL
    SELECT data, preco, 'Nova Iguaçu' FROM coletas WHERE nome = 'Nova Iguaçu'
    UNION ALL
    SELECT data, preco, 'Estado do RJ' FROM coletas
)
SELECT
    SUBSTR(data, 1, 7) AS mes,
    recorte,
    ROUND(AVG(preco), 3) AS gasolina,
    COUNT(*) AS coletas
FROM recortes
GROUP BY SUBSTR(data, 1, 7), recorte
ORDER BY mes, recorte;


-- @q04_recortes_12m
-- Pergunta 4: Nos últimos 12 meses, qual a diferença de preço entre Nova Iguaçu,
-- Baixada, demais municípios e a capital, em cada combustível?
WITH periodo AS (
    SELECT DATE(MAX(data), 'start of month', '-11 months') AS inicio FROM fato_precos
),
coletas AS (
    SELECT f.produto, f.preco, m.recorte, m.nome
    FROM fato_precos f
    JOIN dim_municipio m ON m.id_municipio = f.id_municipio
    WHERE f.data >= (SELECT inicio FROM periodo)
),
recortes AS (
    SELECT produto, preco, recorte FROM coletas
    UNION ALL
    SELECT produto, preco, 'Nova Iguaçu' FROM coletas WHERE nome = 'Nova Iguaçu'
    UNION ALL
    SELECT produto, preco, 'Estado do RJ' FROM coletas
),
medias AS (
    SELECT produto, recorte, AVG(preco) AS preco_medio, COUNT(*) AS coletas
    FROM recortes
    GROUP BY produto, recorte
)
SELECT
    m.produto,
    m.recorte,
    ROUND(m.preco_medio, 3) AS preco_medio,
    m.coletas,
    ROUND(m.preco_medio - c.preco_medio, 3) AS diferenca_capital,
    ROUND(100.0 * (m.preco_medio / c.preco_medio - 1), 1) AS diferenca_capital_pct
FROM medias m
JOIN medias c ON c.produto = m.produto AND c.recorte = 'Capital'
ORDER BY m.produto, m.preco_medio;


-- @q05_ranking_municipios_12m
-- Pergunta 5: Quais os municípios mais baratos e mais caros nos últimos 12 meses?
-- Só entram municípios com coleta de gasolina em pelo menos 10 dos 12 meses,
-- porque a ANP tirou e recolocou alguns municípios da amostra.
WITH periodo AS (
    SELECT DATE(MAX(data), 'start of month', '-11 months') AS inicio FROM fato_precos
),
por_municipio AS (
    SELECT
        m.nome,
        m.recorte,
        COUNT(DISTINCT CASE WHEN f.produto = 'gasolina' THEN SUBSTR(f.data, 1, 7) END) AS meses_com_gasolina,
        AVG(CASE WHEN f.produto = 'gasolina' THEN f.preco END) AS gasolina,
        AVG(CASE WHEN f.produto = 'etanol' THEN f.preco END) AS etanol,
        AVG(CASE WHEN f.produto = 'diesel_s10' THEN f.preco END) AS diesel_s10,
        COUNT(DISTINCT f.cnpj) AS postos
    FROM fato_precos f
    JOIN dim_municipio m ON m.id_municipio = f.id_municipio
    WHERE f.data >= (SELECT inicio FROM periodo)
    GROUP BY m.id_municipio, m.nome, m.recorte
)
SELECT
    RANK() OVER (ORDER BY gasolina) AS posicao_gasolina,
    nome,
    recorte,
    ROUND(gasolina, 3) AS gasolina,
    ROUND(etanol, 3) AS etanol,
    ROUND(diesel_s10, 3) AS diesel_s10,
    RANK() OVER (ORDER BY etanol) AS posicao_etanol,
    RANK() OVER (ORDER BY diesel_s10) AS posicao_diesel_s10,
    postos,
    meses_com_gasolina
FROM por_municipio
WHERE meses_com_gasolina >= 10
ORDER BY posicao_gasolina;


-- @q06_dispersao_postos_12m
-- Pergunta 6: Na mesma cidade e na mesma semana, quanto varia a gasolina entre o
-- posto mais barato e o mais caro? Só semanas com 5 postos ou mais pesquisados.
WITH periodo AS (
    SELECT DATE(MAX(data), 'start of month', '-11 months') AS inicio FROM fato_precos
),
semanal AS (
    SELECT
        id_municipio,
        semana,
        COUNT(*) AS postos,
        MIN(preco) AS menor,
        MAX(preco) AS maior,
        AVG(preco) AS media
    FROM fato_precos
    WHERE produto = 'gasolina' AND data >= (SELECT inicio FROM periodo)
    GROUP BY id_municipio, semana
    HAVING COUNT(*) >= 5
)
SELECT
    m.nome,
    m.recorte,
    COUNT(*) AS semanas,
    ROUND(AVG(s.postos), 1) AS postos_por_semana,
    ROUND(AVG(s.maior - s.menor), 3) AS diferenca_media,
    ROUND(AVG(100.0 * (s.maior - s.menor) / s.media), 1) AS diferenca_media_pct,
    ROUND(MAX(s.maior - s.menor), 2) AS maior_diferenca
FROM semanal s
JOIN dim_municipio m ON m.id_municipio = s.id_municipio
GROUP BY m.id_municipio, m.nome, m.recorte
HAVING COUNT(*) >= 26
ORDER BY diferenca_media DESC;


-- @q07_etanol_gasolina_semanal_rj
-- Pergunta 7 (base): preço médio semanal de etanol e gasolina no estado.
-- A regra dos 70% é aplicada em Python (src/paridade.py).
SELECT
    semana,
    AVG(CASE WHEN produto = 'etanol' THEN preco END) AS etanol,
    AVG(CASE WHEN produto = 'gasolina' THEN preco END) AS gasolina
FROM fato_precos
WHERE produto IN ('etanol', 'gasolina')
GROUP BY semana
ORDER BY semana;


-- @q08_etanol_gasolina_semanal_municipios
-- Pergunta 7 (base por município): preço médio semanal de etanol e gasolina em
-- cada município, nos últimos 12 meses.
WITH periodo AS (
    SELECT DATE(MAX(data), 'start of month', '-11 months') AS inicio FROM fato_precos
)
SELECT
    m.nome,
    f.semana,
    AVG(CASE WHEN f.produto = 'etanol' THEN f.preco END) AS etanol,
    AVG(CASE WHEN f.produto = 'gasolina' THEN f.preco END) AS gasolina
FROM fato_precos f
JOIN dim_municipio m ON m.id_municipio = f.id_municipio
WHERE f.produto IN ('etanol', 'gasolina') AND f.data >= (SELECT inicio FROM periodo)
GROUP BY m.id_municipio, m.nome, f.semana
ORDER BY m.nome, f.semana;


-- @q09_bandeira_vs_branca_12m
-- Pergunta 8: Posto de bandeira cobra mais que posto bandeira branca?
-- Duas medidas nos últimos 12 meses:
--   media_*: média simples de todas as coletas de cada tipo;
--   diferenca_pareada: média das diferenças calculadas dentro do mesmo município e
--   da mesma semana, para não misturar cidades e momentos diferentes.
WITH periodo AS (
    SELECT DATE(MAX(data), 'start of month', '-11 months') AS inicio FROM fato_precos
),
coletas AS (
    SELECT * FROM fato_precos WHERE data >= (SELECT inicio FROM periodo)
),
simples AS (
    SELECT
        produto,
        AVG(CASE WHEN bandeira_branca = 0 THEN preco END) AS media_com_bandeira,
        AVG(CASE WHEN bandeira_branca = 1 THEN preco END) AS media_branca,
        COUNT(DISTINCT CASE WHEN bandeira_branca = 0 THEN cnpj END) AS postos_com_bandeira,
        COUNT(DISTINCT CASE WHEN bandeira_branca = 1 THEN cnpj END) AS postos_branca
    FROM coletas
    GROUP BY produto
),
pares AS (
    SELECT
        produto,
        id_municipio,
        semana,
        AVG(CASE WHEN bandeira_branca = 0 THEN preco END)
            - AVG(CASE WHEN bandeira_branca = 1 THEN preco END) AS diferenca
    FROM coletas
    GROUP BY produto, id_municipio, semana
    HAVING COUNT(CASE WHEN bandeira_branca = 0 THEN 1 END) > 0
       AND COUNT(CASE WHEN bandeira_branca = 1 THEN 1 END) > 0
)
SELECT
    s.produto,
    ROUND(s.media_com_bandeira, 3) AS media_com_bandeira,
    ROUND(s.media_branca, 3) AS media_branca,
    ROUND(s.media_com_bandeira - s.media_branca, 3) AS diferenca_simples,
    ROUND(AVG(p.diferenca), 3) AS diferenca_pareada,
    ROUND(100.0 * SUM(CASE WHEN p.diferenca > 0 THEN 1 ELSE 0 END) / COUNT(*), 1)
        AS pct_pares_bandeira_mais_cara,
    COUNT(*) AS pares_municipio_semana,
    s.postos_com_bandeira,
    s.postos_branca
FROM simples s
JOIN pares p ON p.produto = s.produto
GROUP BY s.produto, s.media_com_bandeira, s.media_branca, s.postos_com_bandeira, s.postos_branca
ORDER BY s.produto;


-- @q10_gasolina_por_bandeira_12m
-- Pergunta 9: Preço médio da gasolina por bandeira nos últimos 12 meses.
WITH periodo AS (
    SELECT DATE(MAX(data), 'start of month', '-11 months') AS inicio FROM fato_precos
)
SELECT
    bandeira,
    ROUND(AVG(preco), 3) AS gasolina,
    COUNT(*) AS coletas,
    COUNT(DISTINCT cnpj) AS postos,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_coletas
FROM fato_precos
WHERE produto = 'gasolina' AND data >= (SELECT inicio FROM periodo)
GROUP BY bandeira
ORDER BY gasolina;


-- @q13_etanol_gasolina_postos_12m
-- Pergunta 7 (base por posto): etanol e gasolina coletados no mesmo posto e no
-- mesmo dia, nos últimos 12 meses. É a comparação que o motorista faz na bomba.
WITH periodo AS (
    SELECT DATE(MAX(data), 'start of month', '-11 months') AS inicio FROM fato_precos
)
SELECT
    m.nome,
    m.recorte,
    e.cnpj,
    e.data,
    e.preco AS etanol,
    g.preco AS gasolina
FROM fato_precos e
JOIN fato_precos g
    ON g.cnpj = e.cnpj AND g.data = e.data AND g.produto = 'gasolina'
JOIN dim_municipio m ON m.id_municipio = e.id_municipio
WHERE e.produto = 'etanol' AND e.data >= (SELECT inicio FROM periodo)
ORDER BY m.nome, e.cnpj, e.data;
