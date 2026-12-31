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

**Nenhum portal está liberado.** A tabela resume a checagem de 17/11/2026, que não foi refeita.
Antes de ativar uma fonte, releia os termos e registre aqui a data e a conclusão.

| Portal | Termos de uso, segundo a checagem | Acesso | Liberado |
|---|---|---|---|
| Vagas.com | Proíbem coleta automatizada em massa sem autorização | Navegador | Não: exige autorização |
| InfoJobs | Restringem uso comercial dos dados | Requisição simples | Pendente |
| Catho | Restringem reprodução de conteúdo sem autorização | Requisição simples | Pendente |
| Gupy | Sem cláusula específica encontrada | Navegador | Pendente |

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
