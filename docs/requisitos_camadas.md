# Requisitos para as próximas camadas

As camadas Bronze, Silver e Gold (dbt) foram removidas na Fase 1. A raw e a
`tratada.vagas` ([decisão 0004](decisions/0004-camada-tratada.md)) já existem.
Este documento guarda as regras de negócio que valiam nelas e os erros que não podem voltar.
Cada camada nova deve ter plano próprio e partir daqui.

O código antigo continua no git, no commit `293ad19`. Exemplo:

```bash
git show 293ad19:dbt/macros/normalize_job_fields.sql
```

Os documentos das camadas antigas também estão nesse commit. Os que ainda podem ajudar:

- `docs/operations/observabilidade.md`: limites de campos vazios, queda de volume e atraso, e validações de salário;
- `docs/architecture/medallion_layers.md`: lista dos indicadores que existiam;
- `docs/data_dictionary/contracts.md`: colunas da Silver.

---

## 1. Erros encontrados e como evitá-los

A numeração é a da auditoria de 12/2026. "Confirmado" significa reproduzido por execução.

### Problema 1: senioridade quebrava o build (confirmado)

- **Onde:** `dbt/macros/classify_seniority_cascade.sql:42-54`
- **Causa:** `regexp_replace(x, '[^0-9]', '')` sem a flag `'g'` remove só o primeiro caractere. O `cast` para inteiro falha com "Entre 1 e 3 anos", "3 anos" e "Sem experiência".
- **Correção:** extrair o primeiro número com `substring(x from '\d+')` e tratar "Sem experiência" e "Só estágios" à parte. Só acrescentar `'g'` não resolve: "Entre 1 e 3 anos" viraria 13.

### Problema 2: salário na descrição quebrava o build (confirmado)

- **Onde:** `dbt/macros/normalize_job_fields.sql:104,121,128` e `dbt/tests/assert_tech_ambiguos.sql:6`
- **Causa:** o padrão `[0-9.,]+` captura a vírgula final de "R$ 5.000,00," e o `cast` para `numeric` falha. Além disso, a tecnologia `r` casa com "R$".
- **Correção:** usar um padrão monetário estrito, como `\d{1,3}(\.\d{3})*(,\d{1,2})?|\d+(,\d{1,2})?`, e uma regra própria para a linguagem R que ignore "R$".

### Problema 6: exportação e análise salarial com coluna inexistente (por leitura)

- **Onde:** `app/services/export_service.py:44` e `app/services/analytics_service.py:127-128`
- **Causa:** o mart renomeou `salario` para `salario_texto`. Os testes usavam um DataFrame simulado com o nome antigo.
- **Correção:** testar todo consumidor contra a tabela real, não contra uma simulação.

### Problema 7: vagas fora do tema nos indicadores (confirmado)

- **Onde:** todos os `dbt/models/marts/*.sql`
- **Causa:** a documentação dizia que a Silver filtrava `is_relevant`, mas nenhum modelo aplicava o filtro.
- **Correção:** aplicar o filtro em um único modelo, do qual todos os indicadores dependam, e testar que nenhuma vaga irrelevante chega ao fim.

### Problema 8: saúde das fontes sempre errada (confirmado)

- **Onde:** `dbt/models/marts/mart_saude_pipeline.sql:21-32`
- **Causa:** o modelo procurava `'SUCCESS'` e o Python gravava `'success'`.
- **Correção:** usar os valores da restrição `CHECK` de `raw.execucoes.status`: `sucesso`, `vazio`, `parcial`, `falha`, `bloqueado`, `nao_permitido`, `pulada` e `reativada`.

### Problema 14: contagens infladas por duplicatas (por leitura)

- **Onde:** `mart_salarios`, `mart_demanda_tecnologias` e `mart_vagas_por_origem_localidade`
- **Causa:** não filtravam `is_canonical`.
- **Correção:** os indicadores partem de um modelo com uma linha por vaga. A raw tem uma linha por vaga **por coleta**, então contar direto nela infla qualquer número.

### Problema 15: extração errada

| Erro | Situação | Correção |
|---|---|---|
| "Nível: Pleno" na descrição nunca era reconhecido | Confirmado | No PostgreSQL, limite de palavra é `\y`, não `\b`; tratar acentos |
| "Até R$ 2.000" virava mínimo e máximo de 2.000 | Confirmado | "Até" só define o máximo; "A partir de" só define o mínimo |
| `plsql` não casava com "PL/SQL" | Confirmado | Aceitar `pl[/ -]?sql` |
| "sql" e " sql" contados como tecnologias diferentes | Confirmado | Aplicar `trim` depois de separar a lista |
| Data de atualização da Catho sempre NULL | Por leitura | Na raw nova, `data_publicacao` traz o texto "Atualizada Hoje" ou "Publicada Hoje"; separar pelo prefixo |

### Problema 18: monitoramento bloqueava a atualização (por leitura)

- **Onde:** testes dbt de volume, frescor e desvio de 7 dias
- **Causa:** eram `error`, então um dia ruim em um portal impedia atualizar todos os dados.
- **Correção:** erro só para o que corrompe dado (chave duplicada, tipo inválido). Volume e frescor geram aviso.

### Também a considerar

- **Problema 10, tempo no ar:** a raw antiga não registrava visitas sem mudança, e vagas ainda no ar viravam inativas. A raw nova grava toda visita. Primeira e última aparição devem ser calculadas sobre **todas** as linhas da vaga, nunca só sobre a última.
- **Problema 12, usuário do Power BI:** a migração antiga criava `bi_reader` com uma senha de exemplo publicada no GitHub. Criar o usuário sem login e definir a senha fora do repositório.

---

## 2. Regras de negócio a preservar

### Texto vazio

Viram NULL, sem diferenciar maiúsculas: vazio, `-`, `n/a`, "não informado(a)", "localização não informada", "confidencial" e "empresa confidencial". O nome precisa ser igual ao termo inteiro: "Confidencial Seguros S.A." é uma empresa válida.

### Senioridade

Níveis: Estágio/Trainee, Júnior, Pleno, Sênior, Especialista, Coordenador, Liderança, Diretoria e Técnico.

Ordem de decisão:

1. nível informado pelo portal;
2. título, onde "técnico" não conta como nível;
3. nível explícito na descrição;
4. experiência pedida: menos de 3 anos é Júnior, de 3 a menos de 5 é Pleno, 5 ou mais é Sênior;
5. "N anos de experiência" na descrição;
6. NULL.

"PL" significa Pleno, exceto em PL/SQL e PL-300. Guardar se o nível foi informado ou inferido.

### Salário

- Tipos: faixa, exato, a partir de, até, a combinar e não informado.
- Separar "+ N benefícios" do valor.
- "A combinar" só vale quando vem do campo do portal, nunca da descrição.
- Guardar se o valor foi informado ou inferido da descrição.

### Localização e modalidade

- Formato "Cidade - UF", com preposições em minúsculas ("Rio de Janeiro - RJ").
- Modalidades: Presencial, Híbrido e Remoto. "Home office" equivale a Remoto.
- Sem modalidade informada, usar a localização quando ela disser "Home Office", "Remoto" ou "Híbrido".
- Gupy: a empresa pode ser obtida do subdomínio do link.

### Datas

Os textos relativos são resolvidos a partir de `coletado_em`, no fuso de São Paulo.

| Fonte | Texto na raw |
|---|---|
| Vagas.com | "Hoje", "Ontem", "Há 7 dias", "29/07/2026" |
| InfoJobs | "2026/10/30 10:59:00" |
| Catho | "Publicada Hoje", "Publicada Ontem", "Publicada em 26/10", "Atualizada Hoje" |

No InfoJobs, a hora parece vir em relógio de 12 horas sem AM/PM: nas coletas até 01/01/2027, todas
ficaram entre 01h e 12h. Usar só a data até confirmar.

A Catho não informa o ano: usar o mais recente que não fique no futuro. Guardar a precisão (hora, dia ou estimada).

### Mesma vaga

- Entre coletas: `fonte` + `id_externo`; sem ele, `fonte` + `link`.
- Republicada com outro ID: `fonte` + título + empresa + localização, sem acentos nem maiúsculas. Sem empresa ou sem localização, não juntar.
- A mesma vaga em dois portais conta duas vezes.
- Encerramento: mostrar "não vista há X dias", sem afirmar que a vaga encerrou, porque o InfoJobs só lista as 20 primeiras de cada termo. Feito em `tratada.vagas`: X é `dias_sem_ver`.
- Contar os dias até a última coleta **bem-sucedida da mesma fonte**. A regra antiga (`ativa`: vista em 3 dias) usava a última coleta de qualquer fonte, e um bloqueio em um portal tornava suas vagas inativas.

### Relevância

A vaga é do tema quando o **título** contém, como palavra inteira e sem acentos, um destes termos:

dados, data, database, analytics, business intelligence, bi, etl, dbt, machine learning, inteligencia artificial, ia, dba, sql, python, spark, airflow, databricks, snowflake, bigquery.

Na amostra real do Vagas.com, 6 de 28 vagas eram do tema.

### Tecnologias monitoradas

python, sql, aws, azure, gcp, spark, airflow, kafka, docker, kubernetes, postgresql, mysql, oracle, mongodb, power bi, tableau, databricks, snowflake, dbt, bigquery, redshift, excel, git, java, looker, qlik, plsql, r, javascript, terraform.

Os casos de teste rotulados estão em `293ad19:dbt/seeds/classificacao_tecnologias_validacao.csv`. Eles se contradizem sobre "PL/SQL" contar como SQL; decidir antes de reutilizá-los.
