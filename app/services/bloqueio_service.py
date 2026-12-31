"""Decide quando uma fonte bloqueada pode voltar a ser acessada."""
from datetime import UTC, datetime, time, timedelta
from email.utils import parsedate_to_datetime
from itertools import takewhile
from zoneinfo import ZoneInfo

from app.repositories.raw_repository import Execucao
from app.scrapers.base_scraper import ScrapeStatus

FUSO = ZoneInfo("America/Sao_Paulo")
BLOQUEIOS_PARA_PAUSAR = 3


def bloqueado_ate(agora: datetime, retry_after: str | None) -> datetime:
    """Fim do dia em São Paulo ou o prazo do Retry-After, o que for maior."""
    amanha = agora.astimezone(FUSO).date() + timedelta(days=1)
    fim_do_dia = datetime.combine(amanha, time.min, tzinfo=FUSO)
    return max(fim_do_dia, _prazo_do_portal(agora, retry_after) or fim_do_dia)


def _prazo_do_portal(agora: datetime, retry_after: str | None) -> datetime | None:
    """O cabeçalho traz segundos ou uma data HTTP. Valor inválido é ignorado."""
    if not retry_after:
        return None
    try:
        if retry_after.strip().isdecimal():
            return agora + timedelta(seconds=int(retry_after))
        prazo = parsedate_to_datetime(retry_after)
    except (ValueError, OverflowError):
        return None
    return prazo if prazo.tzinfo else prazo.replace(tzinfo=UTC)


def motivo_para_pular(historico: list[Execucao], agora: datetime) -> str | None:
    """Motivo para não acessar a fonte agora, ou None se ela está liberada.

    `historico` vem da execução mais recente para a mais antiga.
    """
    bloqueios = list(takewhile(lambda e: e.status == ScrapeStatus.BLOQUEADO, historico))
    if not bloqueios:
        return None
    if len(bloqueios) >= BLOQUEIOS_PARA_PAUSAR:
        fonte = bloqueios[0].fonte
        return (
            f"pausada após {len(bloqueios)} bloqueios seguidos; "
            f'para reativar: python app/main.py --reativar "{fonte}"'
        )
    prazo = bloqueios[0].bloqueado_ate
    if prazo and prazo > agora:
        return f"bloqueada pelo portal até {prazo.astimezone(FUSO):%d/%m/%Y %H:%M}"
    return None
