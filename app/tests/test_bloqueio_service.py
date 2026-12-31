from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.repositories.raw_repository import Execucao
from app.services.bloqueio_service import bloqueado_ate, motivo_para_pular

AGORA = datetime(2026, 12, 31, 15, 0, tzinfo=UTC)  # 12:00 em São Paulo
FIM_DO_DIA = datetime(2027, 1, 1, 3, 0, tzinfo=UTC)


def historico(*status, ate=FIM_DO_DIA):
    return [
        Execucao(uuid4(), "Catho", s, AGORA, AGORA, bloqueado_ate=ate if s == "bloqueado" else None)
        for s in status
    ]


@pytest.mark.parametrize(
    ("retry_after", "esperado"),
    [
        (None, FIM_DO_DIA),
        ("60", FIM_DO_DIA),
        ("172800", AGORA + timedelta(days=2)),
        ("Sun, 03 Jan 2027 00:00:00 GMT", datetime(2027, 1, 3, tzinfo=UTC)),
        ("texto inválido", FIM_DO_DIA),
        ("9" * 30, FIM_DO_DIA),
    ],
)
def test_prazo_e_o_maior_entre_fim_do_dia_e_retry_after(retry_after, esperado):
    assert bloqueado_ate(AGORA, retry_after) == esperado


@pytest.mark.parametrize(
    "status", [(), ("sucesso", "bloqueado"), ("reativada", "bloqueado", "bloqueado", "bloqueado")]
)
def test_fonte_liberada(status):
    assert motivo_para_pular(historico(*status), AGORA) is None


def test_bloqueio_do_dia_impede_nova_coleta_ate_o_prazo():
    assert "01/01/2027 00:00" in motivo_para_pular(historico("bloqueado"), AGORA)
    assert motivo_para_pular(historico("bloqueado"), FIM_DO_DIA) is None


def test_tres_bloqueios_seguidos_pausam_mesmo_depois_do_prazo():
    tres = historico("bloqueado", "bloqueado", "bloqueado", "sucesso")
    assert "pausada" in motivo_para_pular(tres, AGORA + timedelta(days=30))
    alternados = historico("bloqueado", "sucesso", "bloqueado", "bloqueado")
    assert motivo_para_pular(alternados, AGORA + timedelta(days=30)) is None
