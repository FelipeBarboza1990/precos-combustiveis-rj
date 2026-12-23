-- Banco de preços de combustíveis no RJ (levantamento semanal da ANP).
-- A carga é completa a cada execução, por isso as tabelas são recriadas.

DROP TABLE IF EXISTS fato_precos;
DROP TABLE IF EXISTS dim_municipio;

-- Um município do RJ que aparece na pesquisa da ANP.
CREATE TABLE dim_municipio (
    id_municipio INTEGER     PRIMARY KEY,  -- código IBGE de 7 dígitos
    nome         VARCHAR(60) NOT NULL,     -- nome oficial do IBGE, com acento
    recorte      VARCHAR(30) NOT NULL      -- Capital, Baixada Fluminense ou Demais municípios
);

-- Grão: preço de venda de um produto, em um posto, em um dia de coleta.
CREATE TABLE fato_precos (
    data            DATE          NOT NULL,  -- dia da coleta (AAAA-MM-DD)
    semana          DATE          NOT NULL,  -- segunda-feira da semana da coleta
    id_municipio    INTEGER       NOT NULL REFERENCES dim_municipio (id_municipio),
    cnpj            VARCHAR(14)   NOT NULL,  -- só dígitos
    revenda         VARCHAR(120)  NOT NULL,  -- razão social do posto
    produto         VARCHAR(12)   NOT NULL CHECK (produto IN ('gasolina', 'etanol', 'diesel_s10')),
    preco           NUMERIC(6, 2) NOT NULL CHECK (preco > 0),  -- R$ por litro
    bandeira        VARCHAR(30)   NOT NULL,  -- distribuidora (VIBRA, RAIZEN...) ou BRANCA
    bandeira_branca INTEGER       NOT NULL CHECK (bandeira_branca IN (0, 1)),
    PRIMARY KEY (cnpj, produto, data)
);

CREATE INDEX idx_precos_produto_data ON fato_precos (produto, data);
CREATE INDEX idx_precos_municipio ON fato_precos (id_municipio);
