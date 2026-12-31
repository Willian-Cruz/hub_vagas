"""Único caminho de acesso aos portais. Regras aplicadas a toda requisição:

- robô identificado pelo User-Agent, sem se passar por navegador comum;
- robots.txt lido antes do primeiro acesso; caminho proibido não é acessado;
- um acesso por vez, com intervalo aleatório (ou o Crawl-delay, se for maior);
- 403, 429 e CAPTCHA encerram a coleta da fonte: não há nova tentativa nem contorno;
- nova tentativa só para falha de rede e erro 5xx.
"""
import os
import random
import time
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Route, sync_playwright
from protego import Protego

from app.utils.logger import get_logger

logger = get_logger(__name__)

NOME_DO_ROBO = "hub-vagas-bot"
USER_AGENT = f"{NOME_DO_ROBO}/1.0 (+https://github.com/Willian-Cruz/hub_vagas; contato via issues)"

STATUS_DE_BLOQUEIO = (403, 429)
TIPOS_DISPENSAVEIS = ("image", "media", "font")
MARCAS_DE_CAPTCHA_NO_HTML = ("_cf_chl_opt", "captcha-delivery.com", "px-captcha")
MARCAS_DE_CAPTCHA_NO_TEXTO = (
    "captcha",
    "just a moment",
    "não sou um robô",
    "verifique se você é humano",
    "confirme que você é humano",
    "verify you are human",
)


class ColetaBloqueada(Exception):
    """O portal recusou o robô (403, 429 ou CAPTCHA). A fonte não é mais acessada."""

    def __init__(self, motivo: str, retry_after: str | None = None):
        super().__init__(motivo)
        self.retry_after = retry_after


class AcessoNaoPermitido(Exception):
    """O robots.txt do portal não permite acessar o endereço."""


class FalhaTemporaria(Exception):
    """Falha de rede ou erro 5xx: única situação que admite nova tentativa."""


def parece_captcha(html: str) -> bool:
    if any(marca in html for marca in MARCAS_DE_CAPTCHA_NO_HTML):
        return True
    texto = BeautifulSoup(html, "html.parser").get_text(" ").casefold()
    return any(marca in texto for marca in MARCAS_DE_CAPTCHA_NO_TEXTO)


class ClienteColeta:
    """Acesso a uma fonte durante uma coleta. Criar um por fonte e por execução."""

    TIMEOUT = (10, 30)
    INTERVALO = (2.0, 5.0)
    MAX_NOVAS_TENTATIVAS = 3
    ESPERA_BASE = 2
    MAX_REDIRECIONAMENTOS = 5
    TIMEOUT_NAVEGACAO_MS = 40_000

    def __init__(self, dormir: Callable[[float], None] = time.sleep):
        self._dormir = dormir
        self._sessao = requests.Session()
        self._sessao.headers["User-Agent"] = USER_AGENT
        # Redes com proxy corporativo informam o certificado; o TLS segue validado.
        self._sessao.verify = (
            os.getenv("REQUESTS_CA_BUNDLE") or os.getenv("CURL_CA_BUNDLE") or True
        )
        self._robots: dict[str, Protego] = {}
        self._ultimo_acesso: float | None = None

    def __enter__(self) -> "ClienteColeta":
        return self

    def __exit__(self, *_exc) -> None:
        self._sessao.close()

    # ── Acesso ────────────────────────────────────────────────────────────

    def obter(self, url: str) -> str:
        """HTML de uma página que não depende de JavaScript."""
        for _ in range(self.MAX_REDIRECIONAMENTOS + 1):
            self._exigir_permissao(url)
            resposta = self._requisitar(url)
            if not resposta.is_redirect:
                resposta.raise_for_status()
                return self._decodificar(resposta)
            url = urljoin(url, resposta.headers["Location"])
        raise requests.TooManyRedirects(f"Redirecionamentos demais até {url}")

    def obter_com_navegador(self, url: str, preparar: Callable[[Page], None]) -> str:
        """HTML de uma página montada por JavaScript.

        `preparar` recebe a página já aberta e pode esperar ou rolar. As
        requisições que ela dispara no mesmo portal seguem as mesmas regras.
        """
        self._exigir_permissao(url)
        with sync_playwright() as playwright:
            navegador = playwright.chromium.launch(headless=True)
            try:
                return self._com_novas_tentativas(
                    lambda: self._navegar(navegador, url, preparar), url
                )
            finally:
                navegador.close()

    def aguardar_intervalo(self) -> None:
        """Garante o intervalo mínimo desde o acesso anterior."""
        espera = random.uniform(*self.INTERVALO)
        for regras in self._robots.values():
            espera = max(espera, regras.crawl_delay(NOME_DO_ROBO) or 0)
        if self._ultimo_acesso is not None:
            restante = espera - (time.monotonic() - self._ultimo_acesso)
            if restante > 0:
                self._dormir(restante)
        self._ultimo_acesso = time.monotonic()

    # ── robots.txt ────────────────────────────────────────────────────────

    def _exigir_permissao(self, url: str) -> None:
        if not self._regras(url).can_fetch(url, NOME_DO_ROBO):
            raise AcessoNaoPermitido(f"robots.txt não permite acessar {url}")

    def _regras(self, url: str) -> Protego:
        partes = urlsplit(url)
        origem = f"{partes.scheme}://{partes.netloc}"
        if origem not in self._robots:
            resposta = self._requisitar(f"{origem}/robots.txt", seguir=True)
            # Sem robots.txt (404) não há restrição. 403, 429 e 5xx já viraram exceção.
            conteudo = self._decodificar(resposta) if resposta.ok else ""
            self._robots[origem] = Protego.parse(conteudo)
        return self._robots[origem]

    # ── Requisição simples ────────────────────────────────────────────────

    def _requisitar(self, url: str, seguir: bool = False) -> requests.Response:
        return self._com_novas_tentativas(lambda: self._get(url, seguir), url)

    def _get(self, url: str, seguir: bool) -> requests.Response:
        self.aguardar_intervalo()
        try:
            resposta = self._sessao.get(url, timeout=self.TIMEOUT, allow_redirects=seguir)
        except (requests.ConnectionError, requests.Timeout) as exc:
            raise FalhaTemporaria(f"{type(exc).__name__}: {exc}") from exc
        corpo = self._decodificar(resposta) if resposta.status_code >= 500 else ""
        self._conferir_status(
            resposta.status_code, resposta.headers.get("Retry-After"), url, corpo
        )
        return resposta

    @staticmethod
    def _decodificar(resposta: requests.Response) -> str:
        """Sem charset no cabeçalho, requests assume ISO-8859-1 e estraga os acentos."""
        if "charset" not in resposta.headers.get("Content-Type", "").lower():
            resposta.encoding = resposta.apparent_encoding
        return resposta.text

    # ── Navegador ─────────────────────────────────────────────────────────

    def _navegar(self, navegador, url: str, preparar: Callable[[Page], None]) -> str:
        self.aguardar_intervalo()
        pagina = navegador.new_page(user_agent=USER_AGENT)
        recusas: list[tuple[int, str | None]] = []
        try:
            pagina.route("**/*", lambda rota: self._filtrar_requisicao(rota, url))
            pagina.on("response", lambda resposta: self._anotar_recusa(resposta, url, recusas))
            try:
                resposta = pagina.goto(
                    url, timeout=self.TIMEOUT_NAVEGACAO_MS, wait_until="domcontentloaded"
                )
            except PlaywrightError as exc:
                raise FalhaTemporaria(f"{type(exc).__name__}: {exc}") from exc
            if resposta is not None:
                corpo = pagina.content() if resposta.status >= 500 else ""
                self._conferir_status(
                    resposta.status, resposta.headers.get("retry-after"), url, corpo
                )
                if resposta.status >= 400:
                    raise requests.HTTPError(f"HTTP {resposta.status} em {url}")
            self._exigir_permissao(pagina.url)
            preparar(pagina)
            if recusas:
                self._conferir_status(*recusas[0], url)
            return pagina.content()
        finally:
            pagina.close()

    def _filtrar_requisicao(self, rota: Route, url_da_coleta: str) -> None:
        pedido = rota.request
        do_portal = urlsplit(pedido.url).netloc == urlsplit(url_da_coleta).netloc
        proibido = do_portal and not self._regras(url_da_coleta).can_fetch(
            pedido.url, NOME_DO_ROBO
        )
        if proibido or pedido.resource_type in TIPOS_DISPENSAVEIS:
            rota.abort()
        else:
            rota.continue_()

    @staticmethod
    def _anotar_recusa(resposta, url_da_coleta: str, recusas: list) -> None:
        do_portal = urlsplit(resposta.url).netloc == urlsplit(url_da_coleta).netloc
        if do_portal and resposta.status in STATUS_DE_BLOQUEIO:
            recusas.append((resposta.status, resposta.headers.get("retry-after")))

    # ── Regras de resposta ────────────────────────────────────────────────

    @staticmethod
    def _conferir_status(
        status: int, retry_after: str | None, url: str, corpo: str = ""
    ) -> None:
        if status in STATUS_DE_BLOQUEIO:
            raise ColetaBloqueada(f"HTTP {status} em {url}", retry_after)
        if status >= 500:
            if corpo and parece_captcha(corpo):
                raise ColetaBloqueada(f"CAPTCHA (HTTP {status}) em {url}", retry_after)
            raise FalhaTemporaria(f"HTTP {status} em {url}")

    def _com_novas_tentativas(self, acessar: Callable, url: str):
        for tentativa in range(1, self.MAX_NOVAS_TENTATIVAS + 1):
            try:
                return acessar()
            except FalhaTemporaria as exc:
                espera = self.ESPERA_BASE**tentativa * random.uniform(1, 1.3)
                logger.warning(
                    "%s; nova tentativa %d/%d em %.1fs",
                    exc, tentativa, self.MAX_NOVAS_TENTATIVAS, espera,
                )
                self._dormir(espera)
        return acessar()
