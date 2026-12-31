"""Conexão com o PostgreSQL, criada só no primeiro uso."""
from functools import lru_cache

from sqlalchemy import Engine, create_engine

from app.config.settings import url_do_banco


@lru_cache(maxsize=1)
def obter_engine() -> Engine:
    return create_engine(url_do_banco(), pool_pre_ping=True, hide_parameters=True)
