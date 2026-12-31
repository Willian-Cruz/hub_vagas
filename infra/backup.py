"""Copia o banco inteiro para um arquivo e guarda os 30 mais recentes.

Uso:
    python infra/backup.py

A pasta padrão é ~/backups/hub_vagas; BACKUP_DIR, no .env, muda o destino.
O README explica como restaurar.
"""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from app.config.settings import url_do_banco
from app.notifier import sinalizar
from app.utils.logger import get_logger

logger = get_logger("backup")
COPIAS_GUARDADAS = 30
PADRAO = "hub_vagas_????-??-??_??????.dump"


class BackupFalhou(RuntimeError):
    """A cópia não foi concluída. As anteriores continuam guardadas."""


def pasta_de_backup() -> Path:
    return Path(os.getenv("BACKUP_DIR") or "~/backups/hub_vagas").expanduser()


def fazer_backup(pasta: Path) -> Path:
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    destino = pasta / f"hub_vagas_{datetime.now():%Y-%m-%d_%H%M%S}.dump"
    # Só recebe o nome final depois de conferido: um arquivo cortado nunca parece um backup bom.
    parcial = destino.with_suffix(".parcial")
    try:
        parcial.touch(mode=0o600, exist_ok=False)
        _executar(["pg_dump", "--format=custom", "--no-password", f"--file={parcial}"])
        conteudo = _executar(["pg_restore", "--list", str(parcial)])
        if "TABLE DATA raw vagas" not in conteudo:
            raise BackupFalhou("a cópia não contém raw.vagas")
        parcial.rename(destino)
    finally:
        parcial.unlink(missing_ok=True)
    return destino


def apagar_antigos(pasta: Path) -> list[Path]:
    """Apaga só arquivos com o nome criado aqui, do 31º mais recente em diante."""
    antigos = sorted(pasta.glob(PADRAO), reverse=True)[COPIAS_GUARDADAS:]
    for arquivo in antigos:
        arquivo.unlink()
    return antigos


def _executar(comando: list[str]) -> str:
    """Os dados de acesso vão por variáveis de ambiente, para não aparecerem na lista de processos."""
    url = url_do_banco()
    acesso = {
        "PGHOST": url.host,
        "PGPORT": url.port and str(url.port),
        "PGUSER": url.username,
        "PGPASSWORD": url.password,
        "PGDATABASE": url.database,
        "PGSSLMODE": url.query.get("sslmode"),
    }
    ambiente = os.environ | {nome: valor for nome, valor in acesso.items() if valor}
    try:
        processo = subprocess.run(
            comando, env=ambiente, capture_output=True, text=True, check=True, timeout=1800
        )
    except subprocess.CalledProcessError as exc:
        raise BackupFalhou(f"{comando[0]}: {exc.stderr.strip()[:500]}") from exc
    return processo.stdout


def main() -> int:
    try:
        pasta = pasta_de_backup()
        destino = fazer_backup(pasta)
        apagados = apagar_antigos(pasta)
    except Exception as exc:
        logger.exception("Backup falhou")
        sinalizar(False, f"Backup do banco falhou ({type(exc).__name__}). Veja o log.")
        return 1
    logger.info(
        "Backup criado: %s (%d KB); %d antigo(s) apagado(s)",
        destino, destino.stat().st_size // 1024, len(apagados),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
