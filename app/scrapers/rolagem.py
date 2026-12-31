"""Rolagem de páginas que carregam mais vagas ao chegar ao fim."""
from collections.abc import Callable

from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app.scrapers.cliente import ClienteColeta

ESPERA_INICIAL_MS = 12_000
ESPERA_NOVAS_MS = 6_000
MAX_SEM_NOVIDADE = 3


def rolar_ate_o_fim(cliente: ClienteColeta, seletor: str, max_rolagens: int) -> Callable[[Page], None]:
    """Rola até `max_rolagens` vezes ou até parar de aparecer vaga nova."""

    def preparar(pagina: Page) -> None:
        itens = pagina.locator(seletor)
        try:
            itens.first.wait_for(state="attached", timeout=ESPERA_INICIAL_MS)
        except PlaywrightTimeout:
            return  # sem cards: quem lê o HTML decide se é busca vazia, CAPTCHA ou erro

        sem_novidade = 0
        for _ in range(max_rolagens):
            antes = itens.count()
            cliente.aguardar_intervalo()
            pagina.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            try:
                itens.nth(antes).wait_for(state="attached", timeout=ESPERA_NOVAS_MS)
                sem_novidade = 0
            except PlaywrightTimeout:
                sem_novidade += 1
                if sem_novidade >= MAX_SEM_NOVIDADE:
                    return

    return preparar
