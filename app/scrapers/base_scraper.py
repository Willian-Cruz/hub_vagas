"""Fluxo de coleta comum a todas as fontes."""
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum

from bs4 import BeautifulSoup, Tag

from app.schemas.job_schema import JobSchema
from app.scrapers.cliente import (
    AcessoNaoPermitido,
    ClienteColeta,
    ColetaBloqueada,
    FalhaTemporaria,
    parece_captcha,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ScrapeStatus(StrEnum):
    SUCESSO = "sucesso"
    VAZIO = "vazio"
    PARCIAL = "parcial"
    FALHA = "falha"
    BLOQUEADO = "bloqueado"
    NAO_PERMITIDO = "nao_permitido"


@dataclass(slots=True)
class ScrapeResult:
    fonte: str
    status: ScrapeStatus
    vagas: list[JobSchema] = field(default_factory=list)
    paginas: int = 0
    erro: str | None = None
    retry_after: str | None = None


class BaseScraper(ABC):
    """Percorre termos e páginas de uma fonte. As subclasses dizem apenas onde
    buscar (`_url`), como abrir (`_abrir`) e como ler um card (`_ler_card`)."""

    SOURCE: str
    SCRAPER_VERSION = "2.0.0"
    TERMOS_BUSCA: tuple[str, ...]
    CARD: str
    # Fontes com rolagem infinita têm uma página só por termo.
    PAGINADA = True
    MARCAS_SEM_RESULTADO = (
        "nenhuma vaga",
        "não encontramos vagas",
        "nao encontramos vagas",
        "nenhum resultado",
        "nenhuma oportunidade",
        "no jobs found",
        "no results found",
    )

    @classmethod
    def coletar(cls, cliente: ClienteColeta, max_paginas: int) -> ScrapeResult:
        """Coleta até `max_paginas` no total, divididas entre os termos de busca."""
        vagas: dict[str, JobSchema] = {}
        erros: list[str] = []
        negados: list[str] = []
        paginas = 0
        por_termo = math.ceil(max_paginas / len(cls.TERMOS_BUSCA)) if cls.PAGINADA else 1

        def resultado(status: ScrapeStatus, **extra) -> ScrapeResult:
            logger.info("%s: %s, %d vaga(s), %d página(s)", cls.SOURCE, status, len(vagas), paginas)
            return ScrapeResult(cls.SOURCE, status, list(vagas.values()), paginas, **extra)

        portal_fora = False
        for termo in cls.TERMOS_BUSCA:
            if portal_fora:
                break
            links_do_termo: set[str] = set()
            for numero in range(1, por_termo + 1):
                if paginas >= max_paginas:
                    break
                try:
                    html = cls._abrir(cliente, cls._url(termo, numero), max_paginas)
                    paginas += 1
                    da_pagina, invalidos, cards = cls.parsear(html, termo)
                    if not cards:
                        cls._exigir_sem_captcha(html, termo, numero)
                except ColetaBloqueada as exc:
                    logger.warning("%s bloqueou a coleta: %s", cls.SOURCE, exc)
                    return resultado(
                        ScrapeStatus.BLOQUEADO, erro=str(exc), retry_after=exc.retry_after
                    )
                except AcessoNaoPermitido as exc:
                    logger.warning("%s: %s", cls.SOURCE, exc)
                    negados.append(str(exc))
                    break
                except Exception as exc:
                    logger.exception("%s: falha em '%s', página %d", cls.SOURCE, termo, numero)
                    erros.append(f"'{termo}', página {numero}: {type(exc).__name__}: {exc}")
                    # O cliente já repetiu a tentativa; insistir em outro termo só pesaria no portal.
                    portal_fora = isinstance(exc, FalhaTemporaria)
                    break

                if invalidos:
                    erros.append(
                        f"'{termo}', página {numero}: {invalidos} card(s) sem título ou link"
                    )
                if not cards and not links_do_termo and not cls._sem_resultados(html):
                    erros.append(
                        f"'{termo}', página {numero}: nenhum card '{cls.CARD}' na página"
                    )
                novos = {vaga.link for vaga in da_pagina} - links_do_termo
                if not novos:
                    break  # página vazia ou repetida: fim da lista
                links_do_termo |= novos
                for vaga in da_pagina:
                    vagas.setdefault(vaga.link, vaga)

        erro = "; ".join(erros + negados) or None
        if erro and vagas:
            return resultado(ScrapeStatus.PARCIAL, erro=erro)
        if erros:
            return resultado(ScrapeStatus.FALHA, erro=erro)
        if negados:
            return resultado(ScrapeStatus.NAO_PERMITIDO, erro=erro)
        return resultado(ScrapeStatus.SUCESSO if vagas else ScrapeStatus.VAZIO)

    @classmethod
    def parsear(cls, html: str, termo: str | None = None) -> tuple[list[JobSchema], int, int]:
        """Devolve (vagas, cards sem título ou link, total de cards)."""
        cards = cls._cards(BeautifulSoup(html, "html.parser"))
        vagas: dict[str, JobSchema] = {}
        invalidos = 0
        for card in cards:
            # Copiado antes da leitura, para guardar o card exatamente como veio.
            html_card = str(card)
            campos = cls._ler_card(card)
            if not campos.get("titulo") or not campos.get("link"):
                invalidos += 1
                continue
            vagas.setdefault(
                campos["link"],
                JobSchema(
                    fonte=cls.SOURCE,
                    termo_busca=termo,
                    html_card=html_card,
                    versao_scraper=cls.SCRAPER_VERSION,
                    **campos,
                ),
            )
        return list(vagas.values()), invalidos, len(cards)

    @classmethod
    def _cards(cls, soup: BeautifulSoup) -> list[Tag]:
        return soup.select(cls.CARD)

    @classmethod
    def _abrir(cls, cliente: ClienteColeta, url: str, max_paginas: int) -> str:
        return cliente.obter(url)

    @classmethod
    @abstractmethod
    def _url(cls, termo: str, pagina: int) -> str:
        """Endereço da listagem."""

    @classmethod
    @abstractmethod
    def _ler_card(cls, card: Tag) -> dict:
        """Campos do JobSchema com o texto publicado; None no que o card não traz."""

    @classmethod
    def _exigir_sem_captcha(cls, html: str, termo: str, numero: int) -> None:
        if parece_captcha(html):
            raise ColetaBloqueada(f"CAPTCHA em {cls._url(termo, numero)}")

    @classmethod
    def _sem_resultados(cls, html: str) -> bool:
        texto = BeautifulSoup(html, "html.parser").get_text(" ").casefold()
        return any(marca in texto for marca in cls.MARCAS_SEM_RESULTADO)
