"""Gravação e leitura do schema raw."""
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import Engine, text

from app.schemas.job_schema import JobSchema

_CAMPOS_DA_VAGA = tuple(JobSchema.model_fields)
# Não indicam mudança na vaga: o HTML traz códigos de sessão, e a data relativa
# ("Há 7 dias") muda sozinha.
_FORA_DO_HASH = {"html_card", "termo_busca", "versao_scraper", "data_publicacao"}

_colunas = ("run_id", "coletado_em", *_CAMPOS_DA_VAGA, "hash_conteudo")
_INSERIR_VAGA = text(
    f"INSERT INTO raw.vagas ({', '.join(_colunas)}) "
    f"VALUES ({', '.join(f':{coluna}' for coluna in _colunas)})"
)
_INSERIR_EXECUCAO = text(
    """
    INSERT INTO raw.execucoes
        (run_id, fonte, status, paginas, vagas, erro, bloqueado_ate, iniciado_em, finalizado_em)
    VALUES
        (:run_id, :fonte, :status, :paginas, :vagas, :erro, :bloqueado_ate,
         :iniciado_em, :finalizado_em)
    """
)


@dataclass(slots=True, frozen=True)
class Execucao:
    """Resultado da coleta de uma fonte. Uma linha de raw.execucoes."""

    run_id: UUID
    fonte: str
    status: str
    iniciado_em: datetime
    finalizado_em: datetime
    paginas: int = 0
    vagas: int = 0
    erro: str | None = None
    bloqueado_ate: datetime | None = None


def hash_conteudo(vaga: JobSchema) -> str:
    conteudo = vaga.model_dump(exclude=_FORA_DO_HASH)
    serializado = json.dumps(conteudo, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


class RawRepository:
    def __init__(self, engine: Engine):
        self._engine = engine

    def esquema_existe(self) -> bool:
        with self._engine.connect() as conexao:
            return conexao.execute(
                text("SELECT to_regclass('raw.vagas') IS NOT NULL")
            ).scalar_one()

    def gravar(self, execucao: Execucao, vagas: list[JobSchema] = ()) -> None:
        """Grava a execução e suas vagas juntas: ou entra tudo, ou nada.

        Toda visita vira linha nova, mesmo que a vaga não tenha mudado.
        """
        linhas = [
            {
                "run_id": execucao.run_id,
                "coletado_em": execucao.finalizado_em,
                "hash_conteudo": hash_conteudo(vaga),
                **{campo: _sem_nulo(valor) for campo, valor in vaga.model_dump().items()},
            }
            for vaga in vagas
        ]
        with self._engine.begin() as conexao:
            conexao.execute(
                _INSERIR_EXECUCAO,
                {campo: getattr(execucao, campo) for campo in execucao.__slots__},
            )
            if linhas:
                conexao.execute(_INSERIR_VAGA, linhas)

    def ultimas_execucoes(self, fonte: str, limite: int = 10) -> list[Execucao]:
        """Da mais recente para a mais antiga, sem as puladas."""
        with self._engine.connect() as conexao:
            linhas = conexao.execute(
                text(
                    """
                    SELECT run_id, fonte, status, iniciado_em, finalizado_em,
                           paginas, vagas, erro, bloqueado_ate
                    FROM raw.execucoes
                    WHERE fonte = :fonte AND status <> 'pulada'
                    ORDER BY iniciado_em DESC
                    LIMIT :limite
                    """
                ),
                {"fonte": fonte, "limite": limite},
            )
            return [Execucao(**linha) for linha in linhas.mappings()]


def _sem_nulo(valor: str | None) -> str | None:
    """O PostgreSQL não aceita o caractere NUL em TEXT."""
    return valor.replace("\x00", "") if valor else valor
