"""Regras de acesso aos portais, contra um servidor HTTP local."""
import pytest
import requests

from app.scrapers.cliente import (
    USER_AGENT,
    AcessoNaoPermitido,
    ClienteColeta,
    ColetaBloqueada,
    FalhaTemporaria,
    parece_captcha,
)


def test_le_robots_uma_vez_e_se_identifica_em_todo_acesso(portal, cliente):
    portal.responder("/a", "olá, ação")
    assert cliente.obter(f"{portal.url}/a") == "olá, ação"
    cliente.obter(f"{portal.url}/a")
    assert [caminho for caminho, _ in portal.pedidos] == ["/robots.txt", "/a", "/a"]
    assert {agente for _, agente in portal.pedidos} == {USER_AGENT}
    assert "Mozilla" not in USER_AGENT


@pytest.mark.parametrize("regra", ["Disallow: /vagas", "Disallow: /*?page="])
def test_caminho_proibido_nao_e_acessado(portal, cliente, regra):
    portal.responder("/robots.txt", f"User-agent: *\n{regra}")
    portal.responder("/vagas?page=1", "conteúdo")
    with pytest.raises(AcessoNaoPermitido):
        cliente.obter(f"{portal.url}/vagas?page=1")
    assert portal.caminhos() == []


def test_regra_especifica_para_o_robo_e_respeitada(portal, cliente):
    portal.responder("/robots.txt", "User-agent: *\nAllow: /\n\nUser-agent: hub-vagas-bot\nDisallow: /")
    with pytest.raises(AcessoNaoPermitido):
        cliente.obter(f"{portal.url}/a")


def test_redirecionamento_para_caminho_proibido_nao_e_seguido(portal, cliente):
    portal.responder("/robots.txt", "User-agent: *\nDisallow: /privado")
    portal.responder("/a", status=302, Location="/privado")
    with pytest.raises(AcessoNaoPermitido):
        cliente.obter(f"{portal.url}/a")
    assert portal.caminhos() == ["/a"]


@pytest.mark.parametrize("status", [403, 429])
def test_bloqueio_nao_tem_nova_tentativa(portal, cliente, status):
    portal.responder("/a", status=status, Retry_After="3600")
    with pytest.raises(ColetaBloqueada) as erro:
        cliente.obter(f"{portal.url}/a")
    assert erro.value.retry_after == "3600"
    assert portal.caminhos() == ["/a"]


def test_bloqueio_no_proprio_robots_impede_o_acesso(portal, cliente):
    portal.responder("/robots.txt", status=403)
    with pytest.raises(ColetaBloqueada):
        cliente.obter(f"{portal.url}/a")
    assert portal.caminhos() == []


def test_robots_com_erro_5xx_impede_o_acesso(portal, cliente):
    portal.responder("/robots.txt", status=500)
    with pytest.raises(FalhaTemporaria):
        cliente.obter(f"{portal.url}/a")
    assert portal.caminhos() == []


def test_erro_5xx_tem_nova_tentativa_com_espera_crescente(portal, cliente, monkeypatch, esperas):
    monkeypatch.setattr(ClienteColeta, "INTERVALO", (0, 0))
    portal.responder("/a", status=500)
    portal.responder("/a", status=502)
    portal.responder("/a", "ok")
    assert cliente.obter(f"{portal.url}/a") == "ok"
    assert len(portal.caminhos()) == 3
    assert 2 <= esperas[0] <= 2.6
    assert 4 <= esperas[1] <= 5.2


def test_desiste_depois_de_tres_novas_tentativas(portal, cliente):
    portal.responder("/a", status=503)
    with pytest.raises(FalhaTemporaria):
        cliente.obter(f"{portal.url}/a")
    assert len(portal.caminhos()) == 4


def test_erro_503_com_captcha_e_bloqueio(portal, cliente):
    portal.responder("/a", "<title>Just a moment...</title>", status=503)
    with pytest.raises(ColetaBloqueada):
        cliente.obter(f"{portal.url}/a")
    assert portal.caminhos() == ["/a"]


def test_erro_404_nao_tem_nova_tentativa(portal, cliente):
    with pytest.raises(requests.HTTPError):
        cliente.obter(f"{portal.url}/nao-existe")
    assert portal.caminhos() == ["/nao-existe"]


def test_portal_fora_do_ar_tem_novas_tentativas(portal, cliente, esperas):
    portal.servidor.shutdown()
    portal.servidor.server_close()
    with pytest.raises(FalhaTemporaria):
        cliente.obter(f"{portal.url}/a")
    assert len(esperas) >= ClienteColeta.MAX_NOVAS_TENTATIVAS


def test_intervalo_entre_acessos(portal, cliente, esperas):
    portal.responder("/a")
    cliente.obter(f"{portal.url}/a")
    cliente.obter(f"{portal.url}/a")
    assert len(esperas) == 2  # o primeiro acesso (robots.txt) não espera
    assert all(1.5 < espera <= 5 for espera in esperas)


def test_crawl_delay_maior_que_o_intervalo_prevalece(portal, cliente, esperas):
    portal.responder("/robots.txt", "User-agent: *\nCrawl-delay: 20")
    portal.responder("/a")
    cliente.obter(f"{portal.url}/a")
    assert 19 < esperas[0] <= 20


@pytest.mark.parametrize(
    ("html", "esperado"),
    [
        ("<p>Resolva o CAPTCHA para continuar</p>", True),
        ("<script>window._cf_chl_opt = {}</script>", True),
        ("<script src='https://www.google.com/recaptcha/api.js'></script><p>Vagas</p>", False),
    ],
)
def test_reconhece_captcha(html, esperado):
    assert parece_captcha(html) is esperado
