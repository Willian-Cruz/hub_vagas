# ADR 0003: recomeçar pela raw

- **Data:** 31/12/2026
- **Situação:** aceita
- **Substitui:** 0001, 0002, 001 e ADR-001

## Contexto

A auditoria de 12/2026 mostrou que o dbt quebrava com dados comuns e que os indicadores contavam
vagas fora do tema. Os dados anteriores já tinham sido excluídos.

## Decisão

1. Manter só a raw. As outras camadas voltam uma a uma, cada uma com plano próprio.
2. Gravar cada campo em TEXT, sem conversão, junto com o HTML original do card.
3. Gravar toda visita, mesmo que a vaga não tenha mudado.
4. Trocar `bronze.scrape_runs` por `raw.execucoes`.
5. Não filtrar por relevância na coleta.

## Consequências

- Um erro de interpretação não perde dado: basta reprocessar a raw.
- Dá para saber a primeira e a última vez em que a vaga foi vista, não quando ela saiu do ar: o InfoJobs
  mostra só as 20 primeiras de cada termo, e sumir da lista não prova encerramento (revisto em 01/01/2027).
- A tabela cresce a cada coleta. Contar linhas dela não é contar vagas.
- Datas relativas ("Há 7 dias") dependem de `coletado_em` para serem resolvidas.
