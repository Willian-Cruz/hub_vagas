"""Orquestra a coleta: cada fonte ativa é coletada e gravada na raw em sequência."""
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Engine, text

from app.config.settings import (
    ConfiguracaoInvalida,
    fontes_configuradas,
    max_paginas_por_fonte,
)
from app.notifier import notificar
from app.repositories.raw_repository import Execucao, RawRepository
from app.scrapers import SCRAPERS
from app.scrapers.base_scraper import BaseScraper, ScrapeResult, ScrapeStatus
from app.scrapers.cliente import ClienteColeta
from app.services.bloqueio_service import bloqueado_ate, motivo_para_pular
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Chave fixa da trava do PostgreSQL que impede duas coletas ao mesmo tempo.
ADVISORY_LOCK_KEY = 1794880335682
PULADA = "pulada"
REATIVADA = "reativada"


class ColetaEmAndamento(RuntimeError):
    """Outra execução já está coletando."""


@dataclass(slots=True)
class Resumo:
    run_id: UUID
    execucoes: list[Execucao] = field(default_factory=list)

    @property
    def status(self) -> str:
        """sucesso: nenhuma fonte teve problema. falha: nenhuma trouxe vagas. parcial: o resto."""
        boas = (ScrapeStatus.SUCESSO, ScrapeStatus.VAZIO)
        if self.execucoes and all(e.status in boas for e in self.execucoes):
            return "sucesso"
        return "parcial" if any(e.vagas for e in self.execucoes) else "falha"

    def __str__(self) -> str:
        linhas = [f"Coleta {self.run_id}: {self.status}"]
        for e in self.execucoes:
            detalhe = f" | {e.erro}" if e.erro else ""
            linhas.append(f"- {e.fonte}: {e.status}, {e.vagas} vaga(s){detalhe}")
        return "\n".join(linhas)


def fontes_ativas() -> list[type[BaseScraper]]:
    nomes = fontes_configuradas()
    if not nomes:
        raise ConfiguracaoInvalida(
            "Nenhuma fonte ativa. Defina FONTES_ATIVAS no .env com uma ou mais de: "
            f"{', '.join(SCRAPERS)}."
        )
    # Sem repetição: a mesma fonte duas vezes violaria a chave de raw.execucoes.
    return list(dict.fromkeys(buscar_fonte(nome) for nome in nomes))


def buscar_fonte(nome: str) -> type[BaseScraper]:
    for fonte, scraper in SCRAPERS.items():
        if fonte.casefold() == nome.casefold():
            return scraper
    raise ConfiguracaoInvalida(f"Fonte desconhecida: {nome}. Opções: {', '.join(SCRAPERS)}.")


@contextmanager
def trava_de_execucao(engine: Engine) -> Iterator[None]:
    """A trava pertence à conexão, que fica aberta durante toda a coleta.

    Se o processo morrer, o PostgreSQL encerra a conexão e libera a trava.
    """
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conexao:
        chave = {"chave": ADVISORY_LOCK_KEY}
        if not conexao.execute(text("SELECT pg_try_advisory_lock(:chave)"), chave).scalar_one():
            raise ColetaEmAndamento("Outra coleta já está em andamento.")
        try:
            yield
        finally:
            conexao.execute(text("SELECT pg_advisory_unlock(:chave)"), chave)


class PipelineService:
    def __init__(self, engine: Engine, criar_cliente=ClienteColeta):
        self._engine = engine
        self._repositorio = RawRepository(engine)
        self._criar_cliente = criar_cliente

    def executar(self) -> Resumo:
        """Coleta as fontes ativas. A falha de uma não interrompe as outras."""
        fontes = fontes_ativas()
        max_paginas = max_paginas_por_fonte()
        with trava_de_execucao(self._engine):
            if not self._repositorio.esquema_existe():
                raise ConfiguracaoInvalida(
                    "As tabelas da raw não existem. Rode antes: python infra/migrate.py"
                )
            resumo = Resumo(run_id=uuid4())
            logger.info("Coleta %s: %s", resumo.run_id, ", ".join(f.SOURCE for f in fontes))
            for scraper in fontes:
                resumo.execucoes.append(self._processar(scraper, resumo.run_id, max_paginas))
        logger.info("%s", resumo)
        if resumo.status != "sucesso":
            notificar(f"[hub_vagas] Coleta com status {resumo.status}", str(resumo))
        return resumo

    def reativar(self, nome: str) -> str:
        """Libera uma fonte pausada ou bloqueada. Fica registrado em raw.execucoes."""
        fonte = buscar_fonte(nome).SOURCE
        agora = datetime.now(UTC)
        self._repositorio.gravar(Execucao(uuid4(), fonte, REATIVADA, agora, agora))
        return fonte

    def _processar(self, scraper: type[BaseScraper], run_id: UUID, max_paginas: int) -> Execucao:
        inicio = datetime.now(UTC)
        execucao = Execucao(run_id, scraper.SOURCE, ScrapeStatus.FALHA, inicio, inicio)
        try:
            historico = self._repositorio.ultimas_execucoes(scraper.SOURCE)
            motivo = motivo_para_pular(historico, inicio)
            if motivo:
                logger.warning("%s: %s", scraper.SOURCE, motivo)
                execucao = replace(execucao, status=PULADA, erro=motivo)
                self._repositorio.gravar(execucao)
                return execucao
            resultado = self._coletar(scraper, max_paginas)
            fim = datetime.now(UTC)
            execucao = replace(
                execucao,
                status=resultado.status,
                paginas=resultado.paginas,
                vagas=len(resultado.vagas),
                erro=resultado.erro,
                bloqueado_ate=(
                    bloqueado_ate(fim, resultado.retry_after)
                    if resultado.status == ScrapeStatus.BLOQUEADO
                    else None
                ),
                finalizado_em=fim,
            )
            self._repositorio.gravar(execucao, resultado.vagas)
        except Exception as exc:
            logger.exception("%s: erro ao gravar a coleta", scraper.SOURCE)
            return self._registrar_erro_de_gravacao(execucao, exc)
        return execucao

    def _coletar(self, scraper: type[BaseScraper], max_paginas: int) -> ScrapeResult:
        try:
            with self._criar_cliente() as cliente:
                return scraper.coletar(cliente, max_paginas)
        except Exception as exc:
            logger.exception("%s: a coleta falhou", scraper.SOURCE)
            return ScrapeResult(
                scraper.SOURCE, ScrapeStatus.FALHA, erro=f"{type(exc).__name__}: {exc}"
            )

    def _registrar_erro_de_gravacao(self, execucao: Execucao, exc: Exception) -> Execucao:
        """Nada da fonte foi gravado. Um bloqueio continua registrado como bloqueio."""
        bloqueio = execucao.status == ScrapeStatus.BLOQUEADO
        # Só a primeira linha: as seguintes trazem o conteúdo das vagas. O log tem o erro completo.
        causa = str(exc).partition("\n")[0][:300]
        erro = f"{execucao.vagas} vaga(s) não gravada(s): {type(exc).__name__}: {causa}"
        execucao = replace(
            execucao,
            status=execucao.status if bloqueio else ScrapeStatus.FALHA,
            vagas=0,
            erro=f"{execucao.erro}; {erro}" if execucao.erro else erro,
            finalizado_em=datetime.now(UTC),
        )
        try:
            self._repositorio.gravar(execucao)
        except Exception:
            logger.exception("%s: não foi possível registrar a falha no banco", execucao.fonte)
        return execucao
