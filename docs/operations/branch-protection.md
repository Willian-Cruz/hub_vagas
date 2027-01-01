# Proteção da `main`

Ativa no GitHub desde 01/01/2027.

| Regra | Valor |
|---|---|
| Pull request | Obrigatório, também para o dono do repositório |
| Aprovação de outra pessoa | Não exigida |
| Checks do CI | Os três abaixo, com a branch atualizada com a `main` |
| Reescrever o histórico ou apagar a `main` | Bloqueado |

## Checks obrigatórios

São os nomes dos jobs de `.github/workflows/tests.yml`:

- `Lint, dependências e segredos`
- `Testes`
- `Vulnerabilidades nas dependências`

**Ao renomear um job, atualize também a proteção.** O GitHub continua esperando o nome antigo, e
nenhum pull request pode ser juntado.

## Conferir

```bash
gh api repos/{owner}/{repo}/branches/main/protection
```

Para mudar: Settings → Branches, no GitHub.
