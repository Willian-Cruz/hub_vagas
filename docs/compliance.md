# Compliance da coleta

A coleta não disfarça o robô, não troca de IP e não contorna CAPTCHA. Se um portal recusar o
acesso, o caminho é pedir autorização, usar API ou feed oficial, ou desistir da fonte.

## Regras aplicadas pelo código

Todas ficam em `app/scrapers/cliente.py`, único caminho até os portais.

| Regra | Como funciona |
|---|---|
| Robô identificado | `hub-vagas-bot/1.0`, com o endereço do repositório |
| `robots.txt` | Lido antes do primeiro acesso; caminho proibido não é acessado |
| Intervalo | 2 a 5 segundos, ou o `Crawl-delay` do portal, se for maior |
| Volume | Um acesso por vez; `MAX_PAGINAS_POR_FONTE` por coleta |
| Página de detalhe | Não é acessada |
| Bloqueio (403, 429, CAPTCHA) | Para na hora; volta no dia seguinte ou após o `Retry-After`; pausa após 3 seguidos |
| Nova tentativa | Até 3, só para falha de rede ou erro 5xx |

Em Vagas.com e Gupy, o navegador também busca scripts e estilos, sem o intervalo entre eles.
Imagens, vídeos e fontes não são baixados.

## Situação por portal

**Só o InfoJobs está liberado.** A tabela resume a checagem de 17/11/2026; depois dela, só os termos
do InfoJobs foram revistos. Antes de ativar outra fonte, releia os termos e registre aqui a data e a
conclusão.

| Portal | Termos de uso, segundo a checagem | Acesso | Liberado |
|---|---|---|---|
| Vagas.com | Proíbem coleta automatizada em massa sem autorização | Navegador | Não: exige autorização |
| InfoJobs | Restringem uso comercial dos dados | Requisição simples | Sim: revisado em 31/12/2026 |
| Catho | Restringem reprodução de conteúdo sem autorização | Requisição simples | Pendente |
| Gupy | Sem cláusula específica encontrada | Navegador | Pendente |

### InfoJobs, 31/12/2026

- O responsável pelo projeto revisou os termos de uso e decidiu manter a coleta diária.
- Uma busca na internet não encontrou API pública nem feed oficial do InfoJobs Brasil.
- O portal [developer.infojobs.net](https://developer.infojobs.net/) oferece uma API com busca de vagas
  e exige o cadastro do aplicativo. As páginas lidas não informam se ela cobre o Brasil.

## Como verificar o robots.txt de cada portal

```bash
curl -s https://www.vagas.com.br/robots.txt
curl -s https://www.infojobs.com.br/robots.txt
curl -s https://www.gupy.io/robots.txt
curl -s https://www.catho.com.br/robots.txt
```

## Se um portal pedir remoção

1. Tire a fonte de `FONTES_ATIVAS`.
2. Remova o scraper de `app/scrapers/`.
3. Apague os dados da fonte, se o portal pedir.
4. Registre aqui a data e o motivo.
