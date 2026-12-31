-- Camada raw: dados como o portal publicou, em TEXT, uma linha por vaga por coleta.
-- Só os campos de controle têm tipo próprio.

CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE raw.execucoes (
    run_id         UUID        NOT NULL,
    fonte          TEXT        NOT NULL,
    status         TEXT        NOT NULL,
    paginas        INTEGER     NOT NULL DEFAULT 0,
    vagas          INTEGER     NOT NULL DEFAULT 0,
    erro           TEXT,
    bloqueado_ate  TIMESTAMPTZ,
    iniciado_em    TIMESTAMPTZ NOT NULL,
    finalizado_em  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (run_id, fonte),
    CONSTRAINT execucoes_status_valido CHECK (status IN (
        'sucesso', 'vazio', 'parcial', 'falha',
        'bloqueado', 'nao_permitido', 'pulada', 'reativada'
    ))
);

CREATE INDEX execucoes_fonte_inicio_idx ON raw.execucoes (fonte, iniciado_em DESC);

CREATE TABLE raw.vagas (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id           UUID        NOT NULL,
    coletado_em      TIMESTAMPTZ NOT NULL,
    fonte            TEXT        NOT NULL,
    termo_busca      TEXT,
    id_externo       TEXT,
    link             TEXT        NOT NULL,
    titulo           TEXT        NOT NULL,
    empresa          TEXT,
    senioridade      TEXT,
    localizacao      TEXT,
    descricao        TEXT,
    salario          TEXT,
    modalidade       TEXT,
    experiencia      TEXT,
    escolaridade     TEXT,
    qtd_posicoes     TEXT,
    data_publicacao  TEXT,
    html_card        TEXT        NOT NULL,
    hash_conteudo    TEXT        NOT NULL,
    versao_scraper   TEXT        NOT NULL,
    CONSTRAINT vagas_uma_por_coleta UNIQUE (run_id, fonte, link),
    CONSTRAINT vagas_execucao_fk FOREIGN KEY (run_id, fonte)
        REFERENCES raw.execucoes (run_id, fonte)
);

CREATE INDEX vagas_fonte_link_idx ON raw.vagas (fonte, link, coletado_em DESC);

COMMENT ON TABLE raw.vagas IS 'Uma linha por vaga por coleta, com o texto publicado pelo portal.';
COMMENT ON COLUMN raw.vagas.termo_busca IS 'Primeiro termo que encontrou a vaga nesta coleta.';
COMMENT ON COLUMN raw.vagas.html_card IS 'HTML original do card, para reprocessar se o parser errar.';
COMMENT ON COLUMN raw.vagas.hash_conteudo IS 'SHA-256 dos textos da vaga, sem data_publicacao, que muda sozinha ("Há 7 dias").';
COMMENT ON COLUMN raw.execucoes.bloqueado_ate IS 'Até quando a fonte não deve ser acessada após um bloqueio.';
