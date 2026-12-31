import copy
from urllib.parse import urljoin

from bs4 import Tag

from app.constants.selectors import (
    CATHO_COMPANY_PARAGRAPH,
    CATHO_JOB_CARD,
    CATHO_LOCATION_ICON,
    CATHO_SALARY_ICON,
    CATHO_TAG,
    CATHO_TITLE,
)
from app.scrapers.base_scraper import BaseScraper
from app.utils.text_utils import texto_do_elemento, texto_ou_none


class CathoScraper(BaseScraper):
    """Catho: listagem paginada. O card não traz descrição, experiência,
    escolaridade, modalidade nem senioridade."""

    SOURCE = "Catho"
    BASE_URL = "https://www.catho.com.br"
    TERMOS_BUSCA = (
        "engenheiro-de-dados",
        "analista-de-dados",
        "analytics-engineer",
        "cientista-de-dados",
        "data-engineer",
    )
    CARD = CATHO_JOB_CARD

    @classmethod
    def _url(cls, termo: str, pagina: int) -> str:
        return f"{cls.BASE_URL}/vagas/{termo}/?page={pagina}"

    @classmethod
    def _ler_card(cls, card: Tag) -> dict:
        ancora = card.select_one(CATHO_TITLE)
        href = texto_ou_none(ancora.get("href")) if ancora else None
        if href is None:
            return {}
        qtd_posicoes, localizacao = cls._posicoes_e_local(card)
        return {
            "titulo": texto_do_elemento(ancora) or texto_ou_none(ancora.get("title")),
            "link": urljoin(cls.BASE_URL, href),
            "id_externo": texto_ou_none(card.get("data-offer-item")),
            "empresa": cls._empresa(card),
            "localizacao": localizacao,
            "salario": texto_do_elemento(cls._paragrafo_do_icone(card, CATHO_SALARY_ICON)),
            "qtd_posicoes": qtd_posicoes,
            "data_publicacao": cls._data(card),
        }

    @staticmethod
    def _paragrafo_do_icone(card: Tag, seletor: str) -> Tag | None:
        icone = card.select_one(seletor)
        return icone.find_parent("p") if icone else None

    @staticmethod
    def _empresa(card: Tag) -> str | None:
        """Primeiro parágrafo sem ícone; só o <span>, sem o botão "Por que?"."""
        for paragrafo in card.select(CATHO_COMPANY_PARAGRAPH):
            if not paragrafo.select_one(".icon"):
                return texto_do_elemento(paragrafo.find("span") or paragrafo)
        return None

    @classmethod
    def _posicoes_e_local(cls, card: Tag) -> tuple[str | None, str | None]:
        """"<strong>5 vagas</strong> - Piracicaba" são dois campos: "5 vagas" e "Piracicaba"."""
        paragrafo = copy.copy(cls._paragrafo_do_icone(card, CATHO_LOCATION_ICON))
        if paragrafo is None:
            return None, None
        destaque = paragrafo.find("strong")
        posicoes = texto_do_elemento(destaque.extract()) if destaque else None
        local = texto_do_elemento(paragrafo)
        return posicoes, texto_ou_none(local.lstrip("- ")) if local else None

    @staticmethod
    def _data(card: Tag) -> str | None:
        """Texto como "Publicada Ontem" ou "Atualizada Hoje"; as outras etiquetas não são data."""
        for etiqueta in card.select(CATHO_TAG):
            texto = texto_do_elemento(etiqueta)
            if texto and texto.casefold().startswith(("publicada", "atualizada")):
                return texto
        return None
