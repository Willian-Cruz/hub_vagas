"""Coleta vagas dos portais ativos e grava na camada raw.

Uso:
    python app/main.py                      # coleta as fontes de FONTES_ATIVAS
    python app/main.py --reativar Catho     # libera uma fonte pausada por bloqueio

Código de saída: 0 sucesso, 1 falha, 2 parcial.
"""
import argparse
import sys

from sqlalchemy.exc import SQLAlchemyError

from app.config.settings import ConfiguracaoInvalida
from app.database.connection import obter_engine
from app.notifier import notificar
from app.services.pipeline_service import ColetaEmAndamento, PipelineService
from app.utils.logger import get_logger

logger = get_logger(__name__)
CODIGO_DE_SAIDA = {"sucesso": 0, "falha": 1, "parcial": 2}


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coleta vagas e grava na camada raw.")
    parser.add_argument("--reativar", metavar="FONTE", help="libera uma fonte pausada por bloqueio")
    opcoes = parser.parse_args(argumentos)
    try:
        pipeline = PipelineService(obter_engine())
        if opcoes.reativar:
            print(f"Fonte reativada: {pipeline.reativar(opcoes.reativar)}")
            return 0
        return CODIGO_DE_SAIDA[pipeline.executar().status]
    except (ConfiguracaoInvalida, ColetaEmAndamento) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        logger.exception("Falha no banco de dados")
        notificar("[hub_vagas] Falha no banco de dados", f"{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
