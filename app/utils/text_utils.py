"""Leitura de texto do HTML, compartilhada pelos scrapers."""
import re

_ESPACOS = re.compile(r"\s+")


def texto_ou_none(texto: str | None) -> str | None:
    """Une espaços e quebras de linha do HTML. Texto vazio vira None."""
    if texto is None:
        return None
    return _ESPACOS.sub(" ", texto).strip() or None


def texto_do_elemento(elemento, separador: str = " ") -> str | None:
    """Texto visível de um elemento do BeautifulSoup; None se ele não existir."""
    return None if elemento is None else texto_ou_none(elemento.get_text(separador))
