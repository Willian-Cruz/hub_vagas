import copy
import re
from urllib.parse import quote, quote_plus, urljoin

from bs4 import Tag

from app.constants.selectors import (
    INFOJOBS_COMPANY,
    INFOJOBS_DATE,
    INFOJOBS_DESCRIPTION,
    INFOJOBS_JOB_CARD,
    INFOJOBS_LOCATION,
    INFOJOBS_LOCATION_NOISE,
    INFOJOBS_METADATA,
    INFOJOBS_METADATA_ICONS,
    INFOJOBS_TITLE,
)
from app.scrapers.base_scraper import BaseScraper
from app.utils.text_utils import texto_do_elemento, texto_ou_none


class InfoJobsScraper(BaseScraper):
    """InfoJobs: a lista cresce ao rolar a tela, e o endereço ignora o número da página.

    Por isso a "página 2" de um termo é a lista das vagas publicadas hoje, um
    filtro do próprio site. Com coleta diária, ela alcança as vagas novas que
    não couberam entre as 20 primeiras.
    """

    SOURCE = "InfoJobs"
    BASE_URL = "https://www.infojobs.com.br/"
    # As vagas do termo vêm no início; o resto da lista é resultado solto.
    AVANCA_SO_NO_TEMA = True
    PAGINAS_POR_TERMO = 2
    TERMOS_BUSCA = (
        "engenheiro de dados",
        "analista de dados",
        "cientista de dados",
        "analytics engineer",
        "data engineer",
    )
    CARD = INFOJOBS_JOB_CARD
    _ID_NO_LINK = re.compile(r"__(\d+)\.aspx")

    @classmethod
    def _url(cls, termo: str, pagina: int) -> str:
        if pagina == 1:
            # Sem ordenar por data: o portal aceita vagas com só uma das palavras do termo.
            return f"{cls.BASE_URL}empregos.aspx?palabra={quote(termo)}"
        return f"{cls.BASE_URL}vagas-de-emprego-{quote_plus(termo)}.aspx?Antiguedad=1"

    @classmethod
    def _ler_card(cls, card: Tag) -> dict:
        href = texto_ou_none(card.get("data-href"))
        if href is None:
            return {}
        id_no_link = cls._ID_NO_LINK.search(href)
        data = card.select_one(INFOJOBS_DATE)
        return {
            "titulo": texto_do_elemento(card.select_one(INFOJOBS_TITLE)),
            "link": urljoin(cls.BASE_URL, href),
            "id_externo": card.get("data-id") or (id_no_link and id_no_link.group(1)),
            "empresa": texto_do_elemento(card.select_one(INFOJOBS_COMPANY)),
            "localizacao": cls._local(card),
            "descricao": cls._descricao(card),
            "data_publicacao": texto_ou_none(data.get("data-value")) if data else None,
            **cls._metadados(card),
        }

    @staticmethod
    def _metadados(card: Tag) -> dict:
        """Salário, experiência, escolaridade e modalidade, reconhecidos pelo ícone."""
        dados: dict = {}
        for item in card.select(INFOJOBS_METADATA):
            icone = item.select_one("svg")
            for classe in icone.get("class", []) if icone else []:
                campo = INFOJOBS_METADATA_ICONS.get(classe)
                if campo:
                    dados.setdefault(campo, texto_do_elemento(item))
        return dados

    @staticmethod
    def _local(card: Tag) -> str | None:
        """Local sem o trecho ", 0 Km de você.", que o portal mantém oculto."""
        for elemento in card.select(INFOJOBS_LOCATION):
            if elemento.select_one("svg") or "d-inline-flex" in (elemento.get("class") or []):
                continue
            local = copy.copy(elemento)
            for oculto in local.select(INFOJOBS_LOCATION_NOISE):
                oculto.decompose()
            return texto_do_elemento(local)
        return None

    @staticmethod
    def _descricao(card: Tag) -> str | None:
        """Último bloco de texto que não é metadado nem a data ("Hoje", "Ontem")."""
        for elemento in reversed(card.select(INFOJOBS_DESCRIPTION)):
            if elemento.select_one("svg") or "text-nowrap" in (elemento.get("class") or []):
                continue
            texto = texto_do_elemento(elemento)
            if texto and texto.casefold() not in {"hoje", "ontem"}:
                return texto
        return None
