# Mapa de campos: Catho e InfoJobs

Onde cada campo está no card da listagem e quais são as armadilhas.

- **Base:** páginas salvas em 11/11/2026, com 20 vagas por portal.
- **Código:** `app/scrapers/catho_scraper.py` e `app/scrapers/infojobs_scraper.py`; seletores em
  `app/constants/selectors.py`.
- **Testes:** `app/tests/test_parsers.py`, com o HTML real de `app/tests/fixtures/`.

A raw guarda o texto como o portal publicou. Interpretar (valor, nível, data) é tarefa das próximas
camadas; as regras estão em [requisitos_camadas.md](requisitos_camadas.md).

Se um teste quebrar porque o portal mudou, salve cards novos em `app/tests/fixtures/` e ajuste os
valores esperados.

## Catho: `li[data-offer-item]`

| Campo | Onde está | Armadilha |
|---|---|---|
| `id_externo` | Atributo `data-offer-item` | |
| `titulo`, `link` | `h2.title_offer a` | O endereço é relativo |
| `empresa` | 1º parágrafo sem ícone dentro de `article` | Empresa anônima vem com o botão "Por que?": ler só o `<span>` |
| `qtd_posicoes`, `localizacao` | Parágrafo com `.i_job_location` | "5 vagas - Piracicaba" são dois campos; o card não traz a UF |
| `salario` | Parágrafo com `.i_salary` | "R$ 3.675 + 2 benefícios", "A partir de R$ 3.000,00", "Até R$ 2.000,00", "A Combinar" |
| `data_publicacao` | `span.tag` que começa com "Publicada" ou "Atualizada" | Não traz o ano; "Atualizada" não é publicação |

O card não traz descrição, experiência, escolaridade, modalidade nem senioridade.

## InfoJobs: `div.js_vacancyLoad`

| Campo | Onde está | Armadilha |
|---|---|---|
| `id_externo`, `link` | `data-id` e `data-href` do próprio card | `.js_rowCard` pega cada vaga duas vezes |
| `titulo` | `h2` | |
| `empresa` | `div.text-body` dentro de `.align-items-baseline` | A nota da empresa vem antes; empresa anônima não tem link |
| `localizacao` | `div.mb-8` | Traz o trecho oculto ", 0 Km de você."; pode ser "Todo Brasil" |
| `salario`, `experiencia`, `escolaridade`, `modalidade` | Blocos com ícone SVG | Reconhecer pelo ícone, nunca pela posição; a modalidade tem três ícones |
| `descricao` | `div.text-medium` | Resumo cortado em cerca de 150 caracteres |
| `data_publicacao` | `.js_date`, atributo `data-value` | Sem fuso, e a hora parece estar em 12 h; o texto visível é só "Hoje" |

O card não traz senioridade. As coordenadas da vaga ficam só em `html_card`.

## O que a amostra mostrou, para as próximas camadas

- Experiência no InfoJobs: 10 de 20 cards. Valores: "Entre 3 e 5 anos", "Sem experiência", "Só estágios".
- Entre 5 cards com nível no título e experiência, 2 divergiam. Por isso o título vem antes da experiência.
- Título com dois níveis: a regra antiga usava o primeiro da ordem Júnior, Pleno, Sênior
  ("Pleno/Sênior" era Pleno).
- Nível possível de identificar: 14 de 20 vagas no InfoJobs e 6 de 20 na Catho.
