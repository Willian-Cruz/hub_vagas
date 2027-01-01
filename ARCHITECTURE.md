# Arquitetura

O projeto tem duas camadas: a raw guarda cada visita como o portal publicou, e a tratada mostra uma
linha por vaga. Os motivos estão nas decisões [0003](docs/decisions/0003-recomecar-pela-raw.md) e
[0004](docs/decisions/0004-camada-tratada.md).

| Parte | Arquivo | Responsabilidade |
|---|---|---|
| Entrada | `app/main.py` | Coletar, reativar uma fonte ou testar o aviso; código de saída |
| Orquestração | `app/services/pipeline_service.py` | Uma coleta por vez, uma fonte após a outra, aviso de problemas |
| Bloqueio | `app/services/bloqueio_service.py` | Decidir se a fonte pode ser acessada |
| Acesso | `app/scrapers/cliente.py` | Único caminho até os portais: identificação, `robots.txt`, intervalo e novas tentativas |
| Fluxo | `app/scrapers/base_scraper.py` | Percorrer termos e páginas e definir o status |
| Portais | `app/scrapers/*_scraper.py` | Endereço e leitura do card |
| Gravação | `app/repositories/raw_repository.py` | Gravar execução e vagas em uma transação |
| Avisos | `app/notifier.py` | Informar o resultado ao Healthchecks.io e, se configurado, por Discord ou e-mail |
| Tabelas e views | `infra/migrations/` | Única definição do banco, inclusive das regras da camada tratada |
| Agendamento | `infra/systemd/` | Coleta diária às 21:00, seguida do backup |
| Backup | `infra/backup.py` | Copiar o banco e manter as 30 cópias mais recentes |
| CI | `.github/workflows/tests.yml` | Lint, testes, segredos e vulnerabilidades |

## Regras

1. A raw não interpreta. Texto de portal entra como foi publicado.
2. Toda visita vira linha nova. Nada é atualizado nem apagado.
3. Cada fonte é gravada assim que termina. A falha de uma não afeta as outras.
4. Um bloqueio é registrado, nunca contornado.
5. Migração aplicada não muda. Toda alteração é um arquivo novo.
6. A camada tratada só lê a raw. Nenhuma vaga é dada como encerrada: mostra-se há quantos dias não é vista.

## Incluir um portal

1. Crie a classe em `app/scrapers/`, com `SOURCE`, `TERMOS_BUSCA`, `CARD`, `_url` e `_ler_card`.
2. Registre-a em `app/scrapers/__init__.py`.
3. Salve HTML real em `app/tests/fixtures/` e inclua-o em `REAIS`, em `app/tests/test_parsers.py`.
4. Registre a análise dos termos em `docs/compliance.md`.
