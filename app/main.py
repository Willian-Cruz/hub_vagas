"""Coleta vagas dos portais ativos e grava na camada raw.

Uso:
    python app/main.py                      # coleta as fontes de FONTES_ATIVAS
    python app/main.py --reativar Catho     # libera uma fonte pausada por bloqueio
    python app/main.py --testar-aviso       # envia um sinal de teste ao Healthchecks.io

Código de saída: 0 sucesso, 1 falha, 2 parcial.
"""
import argparse
import sys

from sqlalchemy.exc import SQLAlchemyError

from app.config.settings import ConfiguracaoInvalida
from app.database.connection import obter_engine
from app.notifier import notificar, sinalizar
from app.services.pipeline_service import ColetaEmAndamento, PipelineService
from app.utils.logger import get_logger

logger = get_logger(__name__)
CODIGO_DE_SAIDA = {"sucesso": 0, "falha": 1, "parcial": 2}


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coleta vagas e grava na camada raw.")
    parser.add_argument("--reativar", metavar="FONTE", help="libera uma fonte pausada por bloqueio")
    parser.add_argument(
        "--testar-aviso", action="store_true", help="envia um sinal de teste ao Healthchecks.io"
    )
    opcoes = parser.parse_args(argumentos)
    if opcoes.testar_aviso:
        enviado = sinalizar(True, "Sinal de teste do hub_vagas")
        print("Sinal enviado." if enviado else "ERRO: sinal não enviado; confira HEALTHCHECK_URL.")
        return 0 if enviado else 1
    try:
        pipeline = PipelineService(obter_engine())
        if opcoes.reativar:
            print(f"Fonte reativada: {pipeline.reativar(opcoes.reativar)}")
            return 0
        resumo = pipeline.executar()
        sinalizar(resumo.status == "sucesso", str(resumo))
        return CODIGO_DE_SAIDA[resumo.status]
    except ColetaEmAndamento as exc:
        # Sem sinal: a outra coleta, que está rodando, envia o dela.
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    except ConfiguracaoInvalida as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        sinalizar(False, str(exc))
        return 1
    except SQLAlchemyError as exc:
        logger.exception("Falha no banco de dados")
        notificar("[hub_vagas] Falha no banco de dados", f"{type(exc).__name__}: {exc}")
        # Só o tipo: a mensagem do banco traz servidor e usuário.
        sinalizar(False, f"Falha no banco de dados ({type(exc).__name__}). Veja o log.")
        return 1
    except Exception as exc:
        logger.exception("Erro inesperado")
        sinalizar(False, f"Erro inesperado ({type(exc).__name__}). Veja o log.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
