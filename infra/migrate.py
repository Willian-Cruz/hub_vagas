"""Aplica, em ordem, os arquivos SQL pendentes de infra/migrations/.

Uso:
    python infra/migrate.py               # aplica as pendentes
    python infra/migrate.py --verificar   # só lista; não grava nada no banco

As aplicadas ficam em public.schema_migrations. Alterar o arquivo de uma
migração já aplicada é erro: crie outra.
"""
import argparse
import hashlib
import sys
from pathlib import Path

from sqlalchemy import Engine, text

from app.config.settings import ConfiguracaoInvalida
from app.database.connection import obter_engine

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
# Impede que duas execuções apliquem a mesma migração ao mesmo tempo.
CHAVE_DA_TRAVA = 1794880335683


def arquivos_migracao(pasta: Path = MIGRATIONS_DIR) -> list[Path]:
    """Arquivos NNN_descricao.sql, em ordem numérica."""
    return sorted(pasta.glob("[0-9][0-9][0-9]_*.sql"))


def checksum(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def migracoes_aplicadas(conexao) -> dict[str, str]:
    """{arquivo: checksum}. Vazio se a tabela de controle ainda não existe."""
    if conexao.execute(text("SELECT to_regclass('public.schema_migrations')")).scalar() is None:
        return {}
    linhas = conexao.execute(text("SELECT arquivo, checksum_sha256 FROM public.schema_migrations"))
    return {arquivo: soma for arquivo, soma in linhas}  # noqa: C416


def aplicar_pendentes(engine: Engine, arquivos: list[Path]) -> list[str]:
    """Aplica tudo em uma transação: se um arquivo falhar, nenhum é aplicado."""
    with engine.begin() as conexao:
        conexao.execute(text("SELECT pg_advisory_xact_lock(:chave)"), {"chave": CHAVE_DA_TRAVA})
        conexao.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS public.schema_migrations (
                    arquivo         TEXT PRIMARY KEY,
                    aplicado_em     TIMESTAMPTZ NOT NULL DEFAULT now(),
                    checksum_sha256 TEXT NOT NULL
                )
                """
            )
        )
        aplicadas = migracoes_aplicadas(conexao)
        novas = [arquivo for arquivo in arquivos if arquivo.name not in aplicadas]
        for arquivo in novas:
            conexao.exec_driver_sql(arquivo.read_text(encoding="utf-8"))
            conexao.execute(
                text(
                    "INSERT INTO public.schema_migrations (arquivo, checksum_sha256) "
                    "VALUES (:arquivo, :checksum)"
                ),
                {"arquivo": arquivo.name, "checksum": checksum(arquivo)},
            )
    return [arquivo.name for arquivo in novas]


def executar(engine: Engine, pasta: Path = MIGRATIONS_DIR, verificar: bool = False) -> int:
    arquivos = arquivos_migracao(pasta)
    with engine.connect() as conexao:
        aplicadas = migracoes_aplicadas(conexao)

    alteradas = [a.name for a in arquivos if aplicadas.get(a.name, checksum(a)) != checksum(a)]
    if alteradas:
        print(f"ERRO: migrações já aplicadas foram alteradas: {', '.join(alteradas)}.")
        print("Desfaça a alteração e crie uma migração nova.")
        return 1

    pendentes = [a for a in arquivos if a.name not in aplicadas]
    if not pendentes:
        print("Nenhuma migração pendente.")
        return 0
    if verificar:
        print(f"Pendentes: {', '.join(a.name for a in pendentes)}. Nada foi gravado.")
        return 0
    for nome in aplicar_pendentes(engine, pendentes):
        print(f"Aplicada: {nome}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Aplica as migrações SQL pendentes.")
    parser.add_argument("--verificar", action="store_true", help="só lista as pendentes")
    opcoes = parser.parse_args()
    try:
        return executar(obter_engine(), verificar=opcoes.verificar)
    except ConfiguracaoInvalida as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
