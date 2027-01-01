-- Camada tratada: uma linha por vaga, calculada da raw na hora da consulta.
-- Regras e motivos: docs/decisions/0004-camada-tratada.md.

CREATE SCHEMA tratada;

CREATE VIEW tratada.vagas AS
WITH visitas AS (
    SELECT *, coalesce(id_externo, link) AS chave
    FROM raw.vagas
),
historico AS (
    SELECT fonte, chave,
           min(coletado_em)       AS primeira_vez_vista,
           max(coletado_em)       AS ultima_vez_vista,
           count(DISTINCT run_id) AS coletas_em_que_apareceu
    FROM visitas
    GROUP BY fonte, chave
),
mais_recente AS (
    SELECT DISTINCT ON (fonte, chave) *
    FROM visitas
    ORDER BY fonte, chave, coletado_em DESC, id DESC
),
-- Coleta parcial ou com falha não prova que a vaga sumiu, então não serve de referência.
referencia AS (
    SELECT fonte, max(finalizado_em) AS ultima_coleta
    FROM raw.execucoes
    WHERE status IN ('sucesso', 'vazio')
    GROUP BY fonte
)
SELECT
    v.fonte,
    v.chave,
    v.link,
    v.titulo,
    v.empresa,
    v.localizacao,
    -- Único lugar com os termos do tema. \y é o limite de palavra no PostgreSQL.
    v.titulo ~* ('\y(dados|data|database|analytics|business intelligence|bi|etl|dbt'
        '|machine learning|intelig[eêÊ]ncia artificial|ia|dba|sql|python|spark|airflow'
        '|databricks|snowflake|bigquery)\y') AS do_tema,
    -- Data impossível, como 2026/02/31, vira NULL em vez de derrubar a consulta.
    CASE WHEN v.fonte = 'InfoJobs'
          AND v.data_publicacao ~ '^[12]\d{3}/(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])( |$)'
         THEN CASE WHEN substr(v.data_publicacao, 9, 2)::int <= extract(day FROM
                        to_date(left(v.data_publicacao, 7), 'YYYY/MM') + interval '1 month - 1 day')
                   THEN to_date(left(v.data_publicacao, 10), 'YYYY/MM/DD') END
    END AS publicada_em,
    h.primeira_vez_vista,
    h.ultima_vez_vista,
    h.coletas_em_que_apareceu,
    h.ultima_vez_vista >= r.ultima_coleta AS na_ultima_coleta,
    CASE WHEN r.ultima_coleta IS NOT NULL THEN greatest(0,
        (r.ultima_coleta AT TIME ZONE 'America/Sao_Paulo')::date
        - (h.ultima_vez_vista AT TIME ZONE 'America/Sao_Paulo')::date)
    END AS dias_sem_ver
FROM mais_recente v
JOIN historico h USING (fonte, chave)
LEFT JOIN referencia r USING (fonte);

COMMENT ON VIEW tratada.vagas IS 'Uma linha por vaga. Não diz se a vaga encerrou, só há quantos dias não é vista.';
COMMENT ON COLUMN tratada.vagas.chave IS 'id_externo ou, sem ele, o link.';
COMMENT ON COLUMN tratada.vagas.do_tema IS 'O título contém um termo de dados, como palavra inteira.';
COMMENT ON COLUMN tratada.vagas.publicada_em IS 'Só InfoJobs, sem a hora, que não é confiável.';
COMMENT ON COLUMN tratada.vagas.primeira_vez_vista IS 'Quando a coleta encontrou a vaga, não quando ela foi publicada.';
COMMENT ON COLUMN tratada.vagas.na_ultima_coleta IS 'Vista na última coleta completa da fonte, ou depois. NULL se a fonte nunca teve uma.';
COMMENT ON COLUMN tratada.vagas.dias_sem_ver IS 'Dias entre a última vez vista e a última coleta completa da fonte, no fuso de São Paulo. NULL se ela nunca teve uma.';
