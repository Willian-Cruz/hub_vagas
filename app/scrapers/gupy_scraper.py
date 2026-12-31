import re
from urllib.parse import quote

from bs4 import BeautifulSoup, Tag

from app.scrapers.base_scraper import BaseScraper
from app.scrapers.cliente import ClienteColeta
from app.scrapers.rolagem import rolar_ate_o_fim
from app.utils.text_utils import texto_do_elemento, texto_ou_none


class GupyScraper(BaseScraper):
    """Portal de vagas da Gupy, montado por JavaScript.

    As classes CSS mudam a cada publicação do portal. O único padrão estável é
    o link <empresa>.gupy.io/jobs/<id>, então o card é o <li> em volta do link
    ou, na falta dele, o elemento que contém o link.

    Não há HTML real salvo desta fonte: os testes usam HTML escrito à mão.
    """

    SOURCE = "Gupy"
    TERMOS_BUSCA = ("engenheiro de dados", "analista de dados", "analytics engineer")
    CARD = "a[href*='.gupy.io/jobs/']"
    PAGINAS_POR_TERMO = 1
    _LINK_DE_VAGA = re.compile(r"https?://[\w.-]+\.gupy\.io/jobs/(\d+)")
    _LOCAL = re.compile(r"(?i:remoto|remote|h[ií]brido|home office|presencial)|\b[A-Z]{2}\b")
    _MODALIDADE = re.compile(r"remoto|remote|h[ií]brido|home office|presencial", re.IGNORECASE)

    @classmethod
    def _url(cls, termo: str, pagina: int) -> str:
        return f"https://portal.gupy.io/job-search/term={quote(termo)}"

    @classmethod
    def _abrir(cls, cliente: ClienteColeta, url: str, max_paginas: int) -> str:
        rolagens = max_paginas // len(cls.TERMOS_BUSCA) - 1
        return cliente.obter_com_navegador(url, rolar_ate_o_fim(cliente, cls.CARD, rolagens))

    @classmethod
    def _cards(cls, soup: BeautifulSoup) -> list[Tag]:
        links = soup.find_all("a", href=cls._LINK_DE_VAGA)
        return [cls._card_do_link(link) for link in links]

    @classmethod
    def _card_do_link(cls, link: Tag) -> Tag:
        card = link.find_parent("li") or link.parent
        # Um elemento com várias vagas é a lista inteira, não um card.
        return card if len(card.find_all("a", href=cls._LINK_DE_VAGA)) == 1 else link

    @classmethod
    def _ler_card(cls, card: Tag) -> dict:
        ancora = card if card.name == "a" else card.find("a", href=cls._LINK_DE_VAGA)
        encontrado = cls._LINK_DE_VAGA.match(ancora["href"])
        textos = [t for t in map(texto_do_elemento, card.find_all(["p", "span"])) if t]
        curtos = [t for t in textos if len(t) <= 60]
        titulo = card.find(["h2", "h3"])
        return {
            "titulo": texto_do_elemento(titulo) or texto_do_elemento(ancora),
            # Sem os parâmetros de rastreio, que mudam o endereço da mesma vaga.
            "link": encontrado.group(0),
            "id_externo": encontrado.group(1),
            "localizacao": next((t for t in curtos if cls._LOCAL.search(t)), None),
            "modalidade": next((t for t in curtos if cls._MODALIDADE.search(t)), None),
            "descricao": texto_ou_none(" ".join(textos)),
        }
