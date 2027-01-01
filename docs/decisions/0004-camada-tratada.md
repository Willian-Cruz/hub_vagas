# ADR 0004: primeira camada nova, uma linha por vaga

- **Data:** 01/01/2027
- **Situação:** aceita
- **Parte de:** [decisão 0003](0003-recomecar-pela-raw.md) e [requisitos das camadas](../requisitos_camadas.md)

## Objetivo

Responder, sem contar a mesma vaga duas vezes:

- Quais vagas de dados existem e quais apareceram na última coleta?
- Quando cada uma foi vista pela primeira e pela última vez?
- Há quantos dias não aparece?

## O que os dados mostram (9 coletas do InfoJobs, 31/12/2026 e 01/01/2027)

| Verificação | Resultado |
|---|---|
| Linhas na raw e vagas distintas | 436 e 79 |
| Vagas sem `id_externo`, ou com mais de um link | Nenhuma |
| Vagas do tema, pela regra dos requisitos | 39; as outras 40 são de áreas como compras e engenharia civil |
| Vagas que mudaram de conteúdo entre coletas | Nenhuma, em dois dias |
| Datas de publicação fora do formato `AAAA/MM/DD HH:MM:SS` | Nenhuma |
| Tempo da consulta | 12 ms; meio segundo com um ano simulado de coletas (cerca de 24 mil linhas) |

São só dois dias de coleta, um deles feriado. Dá para validar a estrutura, não tendências.

## Decisão

Criar o schema `tratada` com uma **view**, `tratada.vagas`, pela migração `infra/migrations/002_tratada_vagas.sql`.

**Por que view, e não tabela:** ela lê a raw na hora da consulta. Está sempre atualizada, não acrescenta
uma etapa que possa falhar depois da coleta, e corrigir uma regra vale para todo o histórico. Se um dia
ficar lenta, vira tabela sem mudar os nomes das colunas.

### Colunas

| Coluna | Tipo | Regra |
|---|---|---|
| `fonte`, `chave` | TEXT | Identificam a vaga. `chave` é o `id_externo` ou, sem ele, o `link` |
| `link`, `titulo`, `empresa`, `localizacao` | TEXT | Da visita mais recente, como o portal publicou |
| `do_tema` | BOOLEAN | O título contém um dos termos de relevância, como palavra inteira |
| `publicada_em` | DATE | Só InfoJobs, por enquanto, e sem a hora, que não é confiável; NULL nas outras fontes |
| `primeira_vez_vista`, `ultima_vez_vista` | TIMESTAMPTZ | Sobre **todas** as visitas |
| `coletas_em_que_apareceu` | BIGINT | Número de coletas com a vaga |
| `na_ultima_coleta` | BOOLEAN | Vista na última coleta completa da mesma fonte, ou depois dela |
| `dias_sem_ver` | INTEGER | Dias, no fuso de São Paulo, entre a última vez vista e essa coleta; nunca negativo |

Coleta completa é a de status `sucesso` ou `vazio`. Se a fonte nunca teve uma, as duas últimas colunas são NULL.

### Regras

1. **Nenhuma vaga é chamada de encerrada.** `dias_sem_ver` é o próprio "não vista há X dias": o X é calculado
   para cada vaga, e não é preciso fixar um limite. Quem consulta escolhe o corte.
2. **A contagem vai até a última coleta completa da fonte, não até hoje.** Computador desligado ou portal
   bloqueado não fazem as vagas parecerem sumidas. Coleta parcial ou com falha não serve de referência.
3. **Vagas fora do tema ficam na view, marcadas.** Assim dá para conferir a regra. Todo indicador futuro
   filtra por `do_tema`.
4. **Os termos do tema ficam em um único lugar**, a própria view.

### O que a view não diz

- Quando a vaga saiu do ar. O InfoJobs mostra só as 20 primeiras de cada termo.
- A data real de surgimento: `primeira_vez_vista` é quando a coleta a encontrou.
- Republicação com outro ID: conta como vaga nova. Não houve caso para testar; a regra fica para depois.

## Fora desta etapa

Salário, senioridade, modalidade, localização padronizada, tecnologias, datas da Catho e do Vagas.com,
indicadores e painel. Cada um terá sua etapa.

## Implementação (item 4.2)

1. Migração 002 com o schema, a view e os comentários das colunas.
2. Testes com banco, escritos a partir das regras:
   - a mesma vaga em várias coletas vira uma linha, com a primeira e a última visita certas;
   - sem `id_externo`, a chave é o link; o mesmo ID em duas fontes são duas vagas;
   - coleta com falha, bloqueada ou parcial depois da última visita não aumenta `dias_sem_ver`;
   - coleta com sucesso sem a vaga aumenta, inclusive perto da meia-noite de São Paulo;
   - títulos reais do tema e fora dele, e palavras parecidas, como "Database" e "Sabiá";
   - data fora do formato vira NULL, sem derrubar a consulta;
   - a cópia de segurança restaura a view.
3. Conferência com os dados reais: 79 vagas ou mais, e igual à contagem de vagas distintas na raw.
4. Documentos: dicionário de dados, ARCHITECTURE, README e CHANGELOG.
5. Pull request com o CI aprovado. Só então, backup e migração no banco deste computador.

**Concluído quando:** os testes passam no CI e, no banco real, a view tem exatamente uma linha por vaga da raw.

**Para desfazer:** uma migração que apaga a view. A raw não é alterada em nenhum momento.
