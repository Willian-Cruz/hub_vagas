"""Paginação, limites e status da coleta de uma fonte."""
import pytest

from app.scrapers.base_scraper import BaseScraper, ScrapeStatus


def pagina(*numeros):
    return "".join(f'<li class="c"><a href="/v/{n}">Vaga {n}</a></li>' for n in numeros)


@pytest.fixture
def fonte(portal):
    class Fonte(BaseScraper):
        SOURCE = "Teste"
        TERMOS_BUSCA = ("a", "b")
        CARD = "li.c"

        @classmethod
        def _url(cls, termo, numero):
            return f"{portal.url}/{termo}{numero}"

        @classmethod
        def _ler_card(cls, card):
            ancora = card.a
            return {"titulo": ancora.text, "link": ancora["href"]} if ancora else {}

    return Fonte


def test_percorre_termos_sem_repetir_vaga(portal, cliente, fonte, caplog):
    portal.responder("/a1", pagina(1, 2))
    portal.responder("/a2", "")
    portal.responder("/b1", pagina(2, 3))
    portal.responder("/b2", pagina(2, 3))  # portal repete a última página
    with caplog.at_level("INFO", logger="app"):
        resultado = fonte.coletar(cliente, 10)
    assert "'b', página 1: 2 card(s), 2 novo(s) no termo, 1 novo(s) na coleta" in caplog.text
    assert resultado.status is ScrapeStatus.SUCESSO
    assert [(v.titulo, v.termo_busca) for v in resultado.vagas] == [
        ("Vaga 1", "a"), ("Vaga 2", "a"), ("Vaga 3", "b"),
    ]
    assert portal.caminhos() == ["/a1", "/b1", "/a2", "/b2"]
    assert resultado.paginas == 4


@pytest.mark.parametrize(
    ("limite", "caminhos"), [(1, ["/a1"]), (2, ["/a1", "/b1"]), (3, ["/a1", "/b1", "/a2"])]
)
def test_limite_de_paginas_vale_para_a_fonte_inteira(portal, cliente, fonte, limite, caminhos):
    for termo in "ab":
        for numero in range(1, 4):
            portal.responder(f"/{termo}{numero}", pagina(f"{termo}{numero}"))
    assert fonte.coletar(cliente, limite).status is ScrapeStatus.SUCESSO
    assert portal.caminhos() == caminhos


def test_bloqueio_encerra_a_fonte_e_mantem_o_que_ja_veio(portal, cliente, fonte):
    portal.responder("/a1", pagina(1))
    portal.responder("/a2", status=429, Retry_After="60")
    portal.responder("/b1", pagina(2))
    resultado = fonte.coletar(cliente, 10)
    assert (resultado.status, resultado.retry_after) == (ScrapeStatus.BLOQUEADO, "60")
    assert len(resultado.vagas) == 2
    assert portal.caminhos() == ["/a1", "/b1", "/a2"]


def test_captcha_com_status_200_e_bloqueio(portal, cliente, fonte):
    portal.responder("/a1", "<p>Resolva o captcha</p>")
    assert fonte.coletar(cliente, 10).status is ScrapeStatus.BLOQUEADO
    assert portal.caminhos() == ["/a1"]


def test_busca_sem_resultado_e_vazio(portal, cliente, fonte):
    for termo in "ab":
        portal.responder(f"/{termo}1", "<p>Nenhuma vaga encontrada</p>")
    assert fonte.coletar(cliente, 10).status is ScrapeStatus.VAZIO


def test_pagina_sem_card_e_sem_aviso_e_falha(portal, cliente, fonte):
    for termo in "ab":
        portal.responder(f"/{termo}1", "<p>layout novo</p>")
    resultado = fonte.coletar(cliente, 10)
    assert resultado.status is ScrapeStatus.FALHA
    assert "li.c" in resultado.erro


def test_card_invalido_e_erro_em_um_termo_deixam_parcial(portal, cliente, fonte):
    portal.responder("/a1", pagina(1) + '<li class="c"></li>')
    portal.responder("/a2", "")
    resultado = fonte.coletar(cliente, 10)  # /b1 responde 404
    assert resultado.status is ScrapeStatus.PARCIAL
    assert "1 card(s) sem título ou link" in resultado.erro
    assert "404" in resultado.erro


def test_portal_fora_do_ar_nao_e_procurado_em_outro_termo(portal, cliente, fonte):
    portal.responder("/a1", status=500)
    portal.responder("/b1", pagina(1))
    assert fonte.coletar(cliente, 10).status is ScrapeStatus.FALHA
    assert set(portal.caminhos()) == {"/a1"}


def test_robots_que_proibe_tudo_e_nao_permitido(portal, cliente, fonte):
    portal.responder("/robots.txt", "User-agent: *\nDisallow: /")
    assert fonte.coletar(cliente, 10).status is ScrapeStatus.NAO_PERMITIDO
    assert portal.caminhos() == []


def test_so_avanca_no_termo_em_que_todos_os_titulos_sao_do_tema(portal, cliente, fonte, monkeypatch):
    def lista(*titulos):
        return "".join(f'<li class="c"><a href="/v/{t}">{t}</a></li>' for t in titulos)

    monkeypatch.setattr(fonte, "AVANCA_SO_NO_TEMA", True)
    monkeypatch.setattr(fonte, "TERMOS_BUSCA", ("ciência de dados", "dados"))
    monkeypatch.setattr(fonte, "_url", lambda termo, n: f"{portal.url}/{palavra(termo)}{n}")
    portal.responder("/ciencia1", lista("CIENCIA DE DADOS Jr", "Ciência e Análise de Dados"))
    portal.responder("/ciencia2", lista("Ciência de Dados Pleno", "Engenheiro Civil"))
    portal.responder("/dados1", lista("Analista de Dados", "Vendedor"))
    resultado = fonte.coletar(cliente, 10)
    assert portal.caminhos() == ["/ciencia1", "/dados1", "/ciencia2"]
    assert len(resultado.vagas) == 6  # nada é filtrado


def palavra(termo):
    return "ciencia" if "ci" in termo else "dados"


def test_limite_de_paginas_por_termo(portal, cliente, fonte, monkeypatch):
    monkeypatch.setattr(fonte, "PAGINAS_POR_TERMO", 2)
    for termo in "ab":
        for numero in range(1, 4):
            portal.responder(f"/{termo}{numero}", pagina(f"{termo}{numero}"))
    fonte.coletar(cliente, 10)
    assert portal.caminhos() == ["/a1", "/b1", "/a2", "/b2"]
