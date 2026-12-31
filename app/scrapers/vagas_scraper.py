import copy
import re
from urllib.parse import urljoin

from bs4 import Tag

from app.constants.selectors import (
    VAGAS_COMPANY,
    VAGAS_DATE,
    VAGAS_DESCRIPTION,
    VAGAS_JOB_CARD,
    VAGAS_LOCATION,
    VAGAS_LOCATION_NOISE,
    VAGAS_POSITIONS,
    VAGAS_SENIORITY,
    VAGAS_TITLE,
)
from app.scrapers.base_scraper import BaseScraper
from app.scrapers.cliente import ClienteColeta
from app.scrapers.rolagem import rolar_ate_o_fim
from app.utils.text_utils import texto_do_elemento, texto_ou_none


class VagasScraper(BaseScraper):
    """Vagas.com: uma página por busca, que carrega mais vagas ao rolar."""

    SOURCE = "Vagas.com"
    BASE_URL = "https://www.vagas.com.br/"
    TERMOS_BUSCA = ("engenheiro-de-dados",)
    CARD = VAGAS_JOB_CARD
    PAGINAS_POR_TERMO = 1
    _ID_NO_LINK = re.compile(r"/vagas/v(\d+)")

    @classmethod
    def _url(cls, termo: str, pagina: int) -> str:
        return f"{cls.BASE_URL}vagas-de-{termo}?ordenar_por=mais_recentes"

    @classmethod
    def _abrir(cls, cliente: ClienteColeta, url: str, max_paginas: int) -> str:
        return cliente.obter_com_navegador(url, rolar_ate_o_fim(cliente, cls.CARD, max_paginas - 1))

    @classmethod
    def _ler_card(cls, card: Tag) -> dict:
        ancora = card.select_one(VAGAS_TITLE)
        href = texto_ou_none(ancora.get("href")) if ancora else None
        if href is None:
            return {}
        id_no_link = cls._ID_NO_LINK.search(href)
        posicoes = texto_do_elemento(card.select_one(VAGAS_POSITIONS))
        return {
            # O atributo title evita os espaços que o <mark> cria no meio das palavras.
            "titulo": texto_ou_none(ancora.get("title")) or texto_do_elemento(ancora, ""),
            "link": urljoin(cls.BASE_URL, href),
            "id_externo": ancora.get("data-id-vaga") or (id_no_link and id_no_link.group(1)),
            "empresa": texto_do_elemento(card.select_one(VAGAS_COMPANY)),
            "senioridade": texto_do_elemento(card.select_one(VAGAS_SENIORITY)),
            "localizacao": cls._local(card),
            "descricao": texto_do_elemento(card.select_one(VAGAS_DESCRIPTION), ""),
            "qtd_posicoes": texto_ou_none(posicoes.lstrip("- ")) if posicoes else None,
            "data_publicacao": texto_do_elemento(card.select_one(VAGAS_DATE)),
        }

    @staticmethod
    def _local(card: Tag) -> str | None:
        """Local sem o balão "A empresa aceita candidaturas de ...", que é outra informação."""
        elemento = copy.copy(card.select_one(VAGAS_LOCATION))
        if elemento is None:
            return None
        for balao in elemento.select(VAGAS_LOCATION_NOISE):
            balao.decompose()
        return texto_do_elemento(elemento)
