# Hub Vagas

Coleta vagas de Dados e Tecnologia em portais brasileiros e acompanha cada uma ao longo do tempo, no PostgreSQL.

O projeto está sendo refeito por etapas. Hoje existem a camada **raw**, com o dado bruto, e a
**tratada**, com uma linha por vaga. O resto será criado aos poucos, a partir de [docs/requisitos_camadas.md](docs/requisitos_camadas.md).

## Como funciona

```mermaid
flowchart LR
    A[Portais<br/>Vagas.com · InfoJobs · Catho · Gupy] --> B[Cliente de coleta<br/>robots.txt · intervalo · bloqueio]
    B --> C[Scrapers<br/>um por portal]
    C --> D[(raw.vagas<br/>raw.execucoes)]
    D --> E[tratada.vagas<br/>uma linha por vaga]
```

- `raw.vagas`: uma linha por vaga **por coleta**, com os textos como o portal publicou e o HTML do card.
- `raw.execucoes`: resultado de cada fonte em cada coleta.
- `tratada.vagas`: uma linha por vaga, com a primeira e a última vez em que foi vista. É uma view: está sempre atualizada.

As colunas estão em [docs/data_dictionary/data_dictionary.md](docs/data_dictionary/data_dictionary.md).

## Instalação (Linux)

Requisitos: **Python 3.11**, PostgreSQL 15 ou mais novo e git.

Se o seu sistema tiver outra versão do Python, o [uv](https://docs.astral.sh/uv/) instala a 3.11
sem alterar a do sistema: `uv venv --python 3.11 --seed .venv` substitui o primeiro comando do passo 1.

### 1. Dependências

Na pasta do projeto:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install --no-deps -e .
playwright install chromium
```

O Chromium só é usado por Vagas.com e Gupy. Se faltarem bibliotecas do sistema, rode
`playwright install-deps chromium`, que pede a senha de administrador.

### 2. Banco

Crie um usuário comum e um banco que pertença a ele. O primeiro comando pede a senha nova:

```bash
sudo -u postgres createuser --pwprompt hub_vagas
sudo -u postgres createdb --owner=hub_vagas hub_vagas
```

### 3. Configuração

```bash
cp .env.example .env
chmod 600 .env
```

Preencha `DB_PASSWORD` no `.env` com a senha criada no passo 2. O git ignora esse arquivo.

### 4. Tabelas

```bash
python infra/migrate.py
```

Com `--verificar`, o comando só lista o que falta, sem gravar nada.

## Coleta

Nenhum portal é acessado por padrão. Antes de ativar uma fonte, leia
[docs/compliance.md](docs/compliance.md) e os termos de uso do portal. Depois, no `.env`:

```bash
FONTES_ATIVAS=InfoJobs
MAX_PAGINAS_POR_FONTE=1
```

```bash
python app/main.py
```

| Código de saída | Significado |
|---|---|
| 0 | Todas as fontes terminaram bem |
| 1 | Nenhuma vaga foi gravada, ou há erro de configuração ou de banco |
| 2 | Parte das fontes teve problema |

O log fica em `logs/pipeline.log`.

### Agendamento diário

```bash
infra/systemd/instalar.sh
loginctl enable-linger
```

O primeiro comando agenda a coleta para as 21:00 de São Paulo. Se o computador estiver desligado,
ela roda quando ele voltar. O segundo permite rodar sem você ter entrado na sessão.

| Para | Comando |
|---|---|
| Ver a próxima execução | `systemctl --user list-timers hub-vagas.timer` |
| Ver o resultado da última | `systemctl --user status hub-vagas.service` |
| Coletar agora | `systemctl --user start hub-vagas.service` |
| Desativar | `systemctl --user disable --now hub-vagas.timer` |

Se mover a pasta do projeto, rode `infra/systemd/instalar.sh` de novo.

### Backup

Ao fim de cada coleta agendada, o banco é copiado para `~/backups/hub_vagas`. Ficam as 30 cópias
mais recentes. Para copiar na hora: `python infra/backup.py`.

As cópias ficam no mesmo computador: protegem contra erro, mas **não contra defeito no disco**.
Para usar outro destino, defina `BACKUP_DIR` no `.env`.

Para restaurar, crie um banco vazio, confira os dados nele e só então troque `DB_NAME` no `.env`:

```bash
sudo -u postgres createdb --owner=hub_vagas hub_vagas_restaurado
pg_restore -h localhost -U hub_vagas -d hub_vagas_restaurado --exit-on-error ARQUIVO.dump
```

### Avisos

O [Healthchecks.io](https://healthchecks.io) avisa por e-mail quando a coleta falha ou não roda,
mesmo com o computador desligado.

1. Crie um *check* com horário `0 21 * * *`, fuso `America/Sao_Paulo` e tolerância de 3 horas.
2. Copie a *ping URL* para `HEALTHCHECK_URL`, no `.env`. Ela é secreta.
3. Teste: `python app/main.py --testar-aviso`

O serviço recebe só o resumo: status, fonte, número de vagas e erro.

Se o envio falhar, ele é repetido por cerca de 4 minutos, para a rede ter tempo de voltar depois
de uma suspensão. Nesse caso, o backup começa só depois das tentativas.

### Quando um portal bloqueia

Com resposta 403, 429 ou CAPTCHA, a coleta daquela fonte para na hora. Ela só volta a ser
acessada no dia seguinte, ou depois do prazo que o portal informar. Após 3 bloqueios seguidos,
fica pausada. Antes de reativar, entenda o motivo:

```bash
python app/main.py --reativar InfoJobs
```

### Consultas úteis

```sql
-- Últimas coletas
SELECT iniciado_em, fonte, status, paginas, vagas, erro
FROM raw.execucoes ORDER BY iniciado_em DESC LIMIT 20;

-- Vagas de dados que apareceram na última coleta
SELECT titulo, empresa, localizacao, publicada_em, link
FROM tratada.vagas WHERE do_tema AND na_ultima_coleta ORDER BY publicada_em DESC;

-- Vagas de dados não vistas há 7 dias ou mais (não quer dizer que encerraram)
SELECT titulo, empresa, ultima_vez_vista, dias_sem_ver
FROM tratada.vagas WHERE do_tema AND dias_sem_ver >= 7 ORDER BY dias_sem_ver;
```

## Testes

```bash
pip install -r requirements-dev.txt
pytest
ruff check app infra
```

Os testes não acessam a internet nem usam o seu `.env`. Os que precisam de banco são ignorados
até você indicar um **banco só para testes**, porque as tabelas dele são apagadas:

```bash
sudo -u postgres createdb --owner=hub_vagas hub_vagas_teste
export HUB_VAGAS_TEST_DATABASE_URL='postgresql+psycopg://hub_vagas:SENHA@localhost:5432/hub_vagas_teste'
pytest
```

## Estrutura

```
app/
  main.py            comando de coleta
  config/            variáveis de ambiente
  scrapers/          cliente de acesso, fluxo comum e um arquivo por portal
  services/          orquestração e regra de bloqueio
  repositories/      gravação na raw
  tests/             testes e HTML real dos portais
infra/
  migrate.py         aplica as migrações
  migrations/        SQL das tabelas
  systemd/           agendamento diário
  backup.py          cópia do banco
docs/                requisitos, decisões e compliance
```

## Situação

- O CI roda lint, testes e verificações de segurança a cada envio à `main`, em cada pull request e toda segunda-feira.
- InfoJobs foi testado no portal real. Vagas.com, Catho e Gupy, só com HTML salvo ou de exemplo.
- Sem `HEALTHCHECK_URL` nem outro canal de aviso, os problemas ficam só no log e em `raw.execucoes`.

Licença MIT.
