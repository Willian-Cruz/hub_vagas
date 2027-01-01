import logging
from datetime import UTC, datetime
from uuid import uuid4

import pytest
import requests
from sqlalchemy.exc import OperationalError

from app import main, notifier
from app.config.settings import ConfiguracaoInvalida, max_paginas_por_fonte, url_do_banco
from app.repositories.raw_repository import Execucao
from app.services.pipeline_service import ColetaEmAndamento, Resumo, fontes_ativas


def test_url_montada_escapa_a_senha(monkeypatch):
    for nome, valor in {"DB_USER": "u", "DB_PASSWORD": "a@b/c", "DB_NAME": "hub"}.items():
        monkeypatch.setenv(nome, valor)
    url = url_do_banco()
    assert url.render_as_string(hide_password=False) == (
        "postgresql+psycopg://u:a%40b%2Fc@localhost:5432/hub"
    )


@pytest.mark.parametrize("prefixo", ["postgres", "postgresql", "postgresql+psycopg2"])
def test_database_url_tem_prioridade_e_usa_psycopg3(monkeypatch, prefixo):
    monkeypatch.setenv("DB_USER", "ignorado")
    monkeypatch.setenv("DATABASE_URL", f"{prefixo}://u:p@servidor/hub")
    url = url_do_banco()
    assert (url.drivername, url.username, url.host) == ("postgresql+psycopg", "u", "servidor")


def test_configuracao_ausente_diz_o_que_falta(monkeypatch):
    monkeypatch.setenv("DB_USER", "u")
    with pytest.raises(ConfiguracaoInvalida, match="DB_PASSWORD, DB_NAME"):
        url_do_banco()


@pytest.mark.parametrize("valor", ["0", "-1", "dez"])
def test_limite_de_paginas_invalido(monkeypatch, valor):
    monkeypatch.setenv("MAX_PAGINAS_POR_FONTE", valor)
    with pytest.raises(ConfiguracaoInvalida):
        max_paginas_por_fonte()


def test_nenhuma_fonte_e_coletada_por_padrao():
    with pytest.raises(ConfiguracaoInvalida, match="Nenhuma fonte ativa"):
        fontes_ativas()


def test_fontes_sem_diferenciar_maiusculas_nem_repetir(monkeypatch):
    monkeypatch.setenv("FONTES_ATIVAS", "catho, vagas.COM,Catho")
    assert [f.SOURCE for f in fontes_ativas()] == ["Catho", "Vagas.com"]
    monkeypatch.setenv("FONTES_ATIVAS", "Indeed")
    with pytest.raises(ConfiguracaoInvalida, match="Indeed"):
        fontes_ativas()


def test_main_sem_configuracao_explica_e_sai_com_1(capsys):
    main.obter_engine.cache_clear()
    assert main.main([]) == 1
    assert "DATABASE_URL" in capsys.readouterr().err


def test_aviso_pelo_webhook(monkeypatch):
    enviados = []

    def post(url, json, timeout):
        enviados.append((url, json))
        resposta = requests.Response()
        resposta.status_code = 204
        return resposta

    monkeypatch.setenv("NOTIFICACAO_WEBHOOK_URL", "https://exemplo/segredo")
    monkeypatch.setattr(notifier.requests, "post", post)
    assert notifier.notificar("assunto", "x" * 5000) is True
    assert enviados[0][0] == "https://exemplo/segredo"
    assert len(enviados[0][1]["content"]) == 2000


def test_falha_no_aviso_nao_interrompe_nem_expoe_o_webhook(monkeypatch, caplog):
    def post(*_args, **_kwargs):
        raise requests.ConnectionError("https://exemplo/segredo")

    monkeypatch.setenv("NOTIFICACAO_WEBHOOK_URL", "https://exemplo/segredo")
    monkeypatch.setattr(notifier.requests, "post", post)
    with caplog.at_level(logging.WARNING, logger="app"):
        assert notifier.notificar("assunto", "corpo") is False
    assert "ConnectionError" in caplog.text
    assert "segredo" not in caplog.text


@pytest.fixture
def sinais(monkeypatch):
    """Sinais recebidos por um Healthchecks.io falso.

    Cada item da fila é o status da resposta ou o erro de rede a levantar.
    """
    recebidos, fila = [], []

    def post(url, data, timeout):
        recebidos.append((url, data.decode()))
        item = fila.pop(0) if fila else 200
        if isinstance(item, Exception):
            raise item
        resposta = requests.Response()
        resposta.status_code = item
        resposta.url = url
        return resposta

    monkeypatch.setenv("HEALTHCHECK_URL", "https://hc.exemplo/segredo/")
    monkeypatch.setattr(notifier.requests, "post", post)
    monkeypatch.setattr(notifier.time, "sleep", lambda _segundos: None)
    recebidos_e_fila = type("Sinais", (), {"recebidos": recebidos, "fila": fila})
    return recebidos_e_fila


def test_sinal_de_sucesso_e_de_falha(sinais):
    assert notifier.sinalizar(True, "tudo certo") is True
    assert notifier.sinalizar(False, "bloqueado") is True
    assert sinais.recebidos == [
        ("https://hc.exemplo/segredo", "tudo certo"),
        ("https://hc.exemplo/segredo/fail", "bloqueado"),
    ]


def test_sinal_insiste_por_minutos_ate_a_rede_voltar(sinais, monkeypatch):
    esperas = []
    monkeypatch.setattr(notifier.time, "sleep", esperas.append)
    # Caso real: o computador acordou e a rede ainda não tinha voltado.
    sinais.fila[:] = [requests.ReadTimeout(), *[requests.ConnectionError()] * 7, 200]
    assert notifier.sinalizar(True, "x") is True
    assert len(sinais.recebidos) == 9
    assert sum(esperas) >= 4 * 60


def test_sinal_desiste_depois_das_tentativas_e_nao_expoe_o_endereco(sinais, caplog):
    sinais.fila[:] = [requests.ConnectionError("https://hc.exemplo/segredo")] * 20
    with caplog.at_level(logging.WARNING, logger="app"):
        assert notifier.sinalizar(True, "x") is False
    assert len(sinais.recebidos) == len(notifier.ESPERAS_DO_SINAL) + 1
    assert "segredo" not in caplog.text


@pytest.mark.parametrize(("status", "tentativas"), [(404, 1), (429, 2), (503, 2)])
def test_sinal_so_desiste_na_hora_se_o_endereco_for_recusado(sinais, status, tentativas):
    sinais.fila[:] = [status, 200]
    assert notifier.sinalizar(True, "x") is (tentativas == 2)
    assert len(sinais.recebidos) == tentativas


def test_sem_endereco_nao_envia_sinal(monkeypatch):
    monkeypatch.setattr(notifier.requests, "post", lambda *_a, **_k: pytest.fail("enviou"))
    assert notifier.sinalizar(True, "x") is False


class PipelineFalso:
    def __init__(self, resultado):
        self.resultado = resultado

    def executar(self):
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado


@pytest.mark.parametrize(
    ("status_da_fonte", "vagas", "codigo", "final_do_endereco"),
    [("sucesso", 5, 0, "/segredo"), ("parcial", 5, 2, "/fail"), ("bloqueado", 0, 1, "/fail")],
)
def test_main_sinaliza_o_resultado(
    sinais, monkeypatch, status_da_fonte, vagas, codigo, final_do_endereco
):
    agora = datetime.now(UTC)
    resumo = Resumo(uuid4(), [Execucao(uuid4(), "Catho", status_da_fonte, agora, agora, 1, vagas)])
    monkeypatch.setattr(main, "obter_engine", lambda: None)
    monkeypatch.setattr(main, "PipelineService", lambda _engine: PipelineFalso(resumo))
    assert main.main([]) == codigo
    [(endereco, corpo)] = sinais.recebidos
    assert endereco.endswith(final_do_endereco)
    assert f"Catho: {status_da_fonte}, {vagas} vaga(s)" in corpo


@pytest.mark.parametrize(
    ("erro", "quantidade"),
    [
        (ConfiguracaoInvalida("falta algo"), 1),
        (OperationalError("SELECT", {}, Exception("usuario_secreto")), 1),
        (KeyError("usuario_secreto"), 1),
        (ColetaEmAndamento("outra"), 0),
    ],
)
def test_main_sinaliza_erros_sem_detalhes_do_banco(sinais, monkeypatch, erro, quantidade):
    monkeypatch.setattr(main, "obter_engine", lambda: None)
    monkeypatch.setattr(main, "PipelineService", lambda _engine: PipelineFalso(erro))
    assert main.main([]) == 1
    assert len(sinais.recebidos) == quantidade
    assert all(url.endswith("/fail") and "secreto" not in corpo for url, corpo in sinais.recebidos)
