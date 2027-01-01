"""Fontes que dependem de JavaScript, com o Chromium real e um portal falso local."""
import os

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from app.scrapers import VagasScraper
from app.scrapers.base_scraper import ScrapeStatus
from app.scrapers.cliente import USER_AGENT

pytestmark = pytest.mark.navegador

CARD = '<li class="vaga"><a class="link-detalhes-vaga" href="/vagas/v{0}" title="Vaga {0}"></a></li>'
PAGINA = f"""
<ul id="lista">{CARD.format(1)}</ul><img src="/logo.png"><div style="height:3000px"></div>
<script>
let n = 1;
addEventListener("scroll", async () => {{
  if (n > 3) return;
  n += 1;
  const r = await fetch("/mais" + n);
  if (r.ok) document.getElementById("lista").insertAdjacentHTML("beforeend", await r.text());
  scrollTo(0, 0);
}});
</script>"""


@pytest.fixture(scope="module", autouse=True)
def chromium():
    try:
        with sync_playwright() as playwright:
            playwright.chromium.launch(headless=True).close()
    except PlaywrightError:
        # No CI, teste pulado esconderia um problema.
        pular = pytest.fail if os.getenv("CI") else pytest.skip
        pular("Chromium ausente: rode playwright install chromium")


@pytest.fixture
def caminho(portal, monkeypatch):
    monkeypatch.setattr(VagasScraper, "BASE_URL", f"{portal.url}/")
    monkeypatch.setattr("app.scrapers.rolagem.ESPERA_NOVAS_MS", 700)
    monkeypatch.setattr("app.scrapers.rolagem.ESPERA_INICIAL_MS", 1500)
    return VagasScraper._url(VagasScraper.TERMOS_BUSCA[0], 1).removeprefix(portal.url)


def test_duas_coletas_seguidas_trazem_as_mesmas_vagas(portal, cliente, caminho):
    portal.responder(caminho, PAGINA)
    for numero in (2, 3):
        portal.responder(f"/mais{numero}", CARD.format(numero))
    primeira = VagasScraper.coletar(cliente, 4)
    segunda = VagasScraper.coletar(cliente, 4)
    assert primeira.status is segunda.status is ScrapeStatus.SUCESSO
    assert [v.titulo for v in primeira.vagas] == ["Vaga 1", "Vaga 2", "Vaga 3"]
    assert primeira.vagas == segunda.vagas
    assert {agente for _, agente in portal.pedidos} == {USER_AGENT}
    assert "/logo.png" not in portal.caminhos()


def test_requisicao_da_pagina_tambem_respeita_robots(portal, cliente, caminho):
    portal.responder("/robots.txt", "User-agent: *\nDisallow: /mais")
    portal.responder(caminho, PAGINA)
    resultado = VagasScraper.coletar(cliente, 3)
    assert [v.titulo for v in resultado.vagas] == ["Vaga 1"]
    assert portal.caminhos() == [caminho]


@pytest.mark.parametrize("onde", ["pagina", "rolagem"])
def test_403_e_bloqueio(portal, cliente, caminho, onde):
    if onde == "pagina":
        portal.responder(caminho, status=403)
    else:
        portal.responder(caminho, PAGINA)
        portal.responder("/mais2", status=403)
    assert VagasScraper.coletar(cliente, 2).status is ScrapeStatus.BLOQUEADO
    assert portal.caminhos().count(caminho) == 1
