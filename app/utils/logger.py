"""Log em JSON, uma linha por evento, no terminal e em logs/pipeline.log.

O arquivo gira ao chegar a 5 MB e guarda 3 cópias. HUB_VAGAS_LOG_DIR muda a pasta.
"""
import json
import logging
import os
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

PASTA_PADRAO = Path(__file__).resolve().parents[2] / "logs"
_RAIZ = "app"


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entrada = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="seconds"),
            "level": record.levelname,
            "component": record.name,
            "mensagem": record.getMessage(),
        }
        if record.exc_info:
            entrada["error"] = self.formatException(record.exc_info)
        return json.dumps(entrada, ensure_ascii=False)


def get_logger(nome: str) -> logging.Logger:
    """Logger do módulo. Os destinos ficam só no logger "app", pai de todos."""
    raiz = logging.getLogger(_RAIZ)
    if not raiz.handlers:
        raiz.setLevel(logging.INFO)
        for destino in (logging.StreamHandler(), _arquivo()):
            destino.setFormatter(JSONFormatter())
            raiz.addHandler(destino)
    return logging.getLogger(nome if nome.startswith(_RAIZ) else f"{_RAIZ}.{nome}")


def _arquivo() -> logging.Handler:
    pasta = Path(os.getenv("HUB_VAGAS_LOG_DIR") or PASTA_PADRAO)
    pasta.mkdir(parents=True, exist_ok=True)
    return RotatingFileHandler(
        pasta / "pipeline.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
