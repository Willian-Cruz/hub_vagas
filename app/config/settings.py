"""Configuração lida das variáveis de ambiente (ou do arquivo .env na raiz do projeto).

Nada é validado ao importar: cada função falha com mensagem clara quando é usada.
"""
import os

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url

load_dotenv(encoding="utf-8")

MAX_PAGINAS_PADRAO = 10


class ConfiguracaoInvalida(RuntimeError):
    """Variável de ambiente ausente ou com valor inválido."""


def url_do_banco() -> URL:
    """Usa DATABASE_URL, se houver; senão, monta a URL com as variáveis DB_*."""
    direta = os.getenv("DATABASE_URL")
    if direta:
        url = make_url(direta.replace("postgres://", "postgresql://", 1))
        if url.drivername in ("postgresql", "postgresql+psycopg2"):
            url = url.set(drivername="postgresql+psycopg")
        return url

    obrigatorias = ("DB_USER", "DB_PASSWORD", "DB_NAME")
    faltando = [nome for nome in obrigatorias if not os.getenv(nome)]
    if faltando:
        raise ConfiguracaoInvalida(
            f"Configure DATABASE_URL ou, no .env, as variáveis: {', '.join(faltando)}."
        )
    sslmode = os.getenv("DB_SSLMODE")
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.getenv("DB_HOST") or "localhost",
        port=_inteiro("DB_PORT", 5432),
        database=os.environ["DB_NAME"],
        query={"sslmode": sslmode} if sslmode else {},
    )


def fontes_configuradas() -> list[str]:
    """Nomes em FONTES_ATIVAS, separados por vírgula. Vazia por padrão: nada é coletado."""
    return [nome.strip() for nome in os.getenv("FONTES_ATIVAS", "").split(",") if nome.strip()]


def max_paginas_por_fonte() -> int:
    """Limite de páginas por fonte em cada coleta, somando todos os termos de busca."""
    return _inteiro("MAX_PAGINAS_POR_FONTE", MAX_PAGINAS_PADRAO)


def _inteiro(nome: str, padrao: int) -> int:
    bruto = os.getenv(nome)
    if not bruto:
        return padrao
    if not bruto.isdecimal() or int(bruto) < 1:
        raise ConfiguracaoInvalida(f"{nome} deve ser um número inteiro maior que zero.")
    return int(bruto)
