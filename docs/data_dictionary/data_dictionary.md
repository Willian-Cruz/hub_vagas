# Dicionário de dados

Definição oficial: `infra/migrations/001_raw.sql`.

## raw.vagas

Uma linha por vaga por coleta. Fora os campos de controle, tudo é TEXT, como o portal publicou.
NULL significa que o card não traz o campo.

| Coluna | Tipo | Conteúdo |
|---|---|---|
| `id` | BIGINT | Chave |
| `run_id` | UUID | Coleta que gravou a linha |
| `coletado_em` | TIMESTAMPTZ | Fim da coleta da fonte |
| `fonte` | TEXT | Vagas.com, InfoJobs, Catho ou Gupy |
| `termo_busca` | TEXT | Primeiro termo que encontrou a vaga |
| `id_externo` | TEXT | Código da vaga no portal |
| `link` | TEXT | Endereço completo |
| `titulo` | TEXT | Título |
| `empresa` | TEXT | Pode ser "Confidencial" |
| `senioridade` | TEXT | Só Vagas.com |
| `localizacao` | TEXT | Ex.: "São Paulo / SP", "Localização não informada" |
| `descricao` | TEXT | Resumo do card; a Catho não traz |
| `salario` | TEXT | InfoJobs e Catho. Ex.: "R$ 3.675 + 2 benefícios" |
| `modalidade` | TEXT | InfoJobs e Gupy |
| `experiencia` | TEXT | Só InfoJobs |
| `escolaridade` | TEXT | Só InfoJobs |
| `qtd_posicoes` | TEXT | Vagas.com e Catho. Ex.: "2 vagas" |
| `data_publicacao` | TEXT | Ex.: "Há 7 dias", "Atualizada Hoje"; a Gupy não traz |
| `html_card` | TEXT | HTML do card |
| `hash_conteudo` | TEXT | Muda quando a vaga muda; não considera `data_publicacao` |
| `versao_scraper` | TEXT | Versão do código que leu o card |

Única por `run_id`, `fonte` e `link`.

"Como o portal publicou" tem três ajustes de leitura, todos conferíveis em `html_card`:
espaços repetidos são unidos; textos ocultos ou de ajuda dentro do campo ficam de fora;
o traço que separa dois campos é retirado.

## raw.execucoes

Uma linha por fonte em cada coleta.

| Coluna | Tipo | Conteúdo |
|---|---|---|
| `run_id`, `fonte` | UUID, TEXT | Chave |
| `status` | TEXT | Ver abaixo |
| `paginas`, `vagas` | INTEGER | Páginas lidas e vagas gravadas |
| `erro` | TEXT | Causa do problema |
| `bloqueado_ate` | TIMESTAMPTZ | Até quando não acessar a fonte |
| `iniciado_em`, `finalizado_em` | TIMESTAMPTZ | Início e fim |

| Status | Significado |
|---|---|
| `sucesso` | Coletou sem problema |
| `vazio` | O portal informou que não há vagas |
| `parcial` | Trouxe vagas, mas houve erro |
| `falha` | Não trouxe vagas por erro |
| `bloqueado` | 403, 429 ou CAPTCHA |
| `nao_permitido` | O `robots.txt` proíbe o acesso |
| `pulada` | Não foi acessada por bloqueio anterior |
| `reativada` | Liberada manualmente |
