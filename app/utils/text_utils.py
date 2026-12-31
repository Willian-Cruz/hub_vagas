"""Leitura de texto do HTML, compartilhada pelos scrapers."""
import re
import unicodedata

_ESPACOS = re.compile(r"\s+")


def texto_ou_none(texto: str | None) -> str | None:
    """Une espaços e quebras de linha do HTML. Texto vazio vira None."""
    if texto is None:
        return None
    return _ESPACOS.sub(" ", texto).strip() or None


def texto_do_elemento(elemento, separador: str = " ") -> str | None:
    """Texto visível de um elemento do BeautifulSoup; None se ele não existir."""
    return None if elemento is None else texto_ou_none(elemento.get_text(separador))


def palavras(texto: str) -> set[str]:
    """Palavras em minúsculas e sem acento, sem as de até 2 letras ("de", "e"). Só para comparar."""
    decomposto = unicodedata.normalize("NFKD", texto.casefold())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return {palavra for palavra in re.findall(r"\w+", sem_acento) if len(palavra) > 2}
