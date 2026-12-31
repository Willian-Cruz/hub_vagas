import logging

import pytest
import requests

from app import main, notifier
from app.config.settings import ConfiguracaoInvalida, max_paginas_por_fonte, url_do_banco
from app.services.pipeline_service import fontes_ativas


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


def test_aviso_pelo_webhook(monkeypatch, portal):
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
