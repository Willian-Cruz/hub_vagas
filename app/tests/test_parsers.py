"""Parsers contra HTML real dos portais (nov/2026). O texto sai como foi publicado.

Se um portal mudar o layout, salve cards novos em fixtures/ e ajuste os valores.
"""
from collections import Counter

import pytest
from bs4 import BeautifulSoup

from app.scrapers import SCRAPERS
from app.tests.conftest import FIXTURES

REAIS = {
    "vagas": ("Vagas.com", "vagas_com_cards.html", 28),
    "infojobs": ("InfoJobs", "infojobs_cards.html", 9),
    "infojobs_nov": ("InfoJobs", "infojobs_cards_2026_11.html", 20),
    "catho": ("Catho", "catho_cards_2026_11.html", 20),
}
CONTROLE = {"fonte", "link", "termo_busca", "html_card", "versao_scraper"}


def ler(nome):
    fonte, arquivo, _ = REAIS[nome]
    html = (FIXTURES / arquivo).read_text(encoding="utf-8")
    return html, *SCRAPERS[fonte].parsear(html, "termo")


def por_id(nome):
    return {vaga.id_externo: vaga for vaga in ler(nome)[1]}


def sem_espacos(texto):
    return "".join(texto.split())


@pytest.mark.parametrize("nome", REAIS)
def test_le_todos_os_cards_com_id_unico(nome):
    _, vagas, invalidos, cards = ler(nome)
    assert (len(vagas), invalidos, cards) == (REAIS[nome][2], 0, REAIS[nome][2])
    assert len({v.id_externo for v in vagas}) == len(vagas)
    assert all(v.link.startswith("https://") and v.termo_busca == "termo" for v in vagas)


@pytest.mark.parametrize("nome", REAIS)
def test_html_do_card_fica_identico_ao_do_portal(nome):
    html, vagas, _, _ = ler(nome)
    cards = BeautifulSoup(html, "html.parser").select(SCRAPERS[REAIS[nome][0]].CARD)
    assert [v.html_card for v in vagas] == [str(card) for card in cards]


@pytest.mark.parametrize("nome", REAIS)
def test_todo_campo_e_texto_que_esta_no_card(nome):
    for vaga in ler(nome)[1]:
        card = BeautifulSoup(vaga.html_card, "html.parser")
        atributos = [str(v) for el in card.find_all(True) for v in el.attrs.values()]
        publicado = sem_espacos(card.get_text() + "|" + "|".join(atributos))
        for campo, valor in vaga.model_dump(exclude=CONTROLE, exclude_none=True).items():
            assert sem_espacos(valor) in publicado, f"{campo}: {valor!r}"


def test_vagas_com_mantem_o_texto_publicado():
    vagas = ler("vagas")[1]
    primeira = vagas[0]
    assert primeira.titulo == "Engenheiro de Dados Sênior"
    assert primeira.empresa == "Confidencial"
    assert primeira.senioridade == "Sênior"
    assert primeira.localizacao == "Localização não informada"
    assert primeira.data_publicacao == "Há 7 dias"
    assert primeira.modalidade is None
    assert "29/07/2026" in {v.data_publicacao for v in vagas}
    assert Counter(v.qtd_posicoes for v in vagas) == {None: 26, "2 vagas": 2}
    assert "100% Home Office" in {v.localizacao for v in vagas}
    assert Counter(v.localizacao for v in vagas)["São Paulo / SP"] == 6
    assert "Engenheiro(a) Geotécnico(a) - Ato" in {v.titulo for v in vagas}


def test_infojobs_mantem_o_texto_publicado():
    vagas = por_id("infojobs_nov")
    vaga = vagas["12210993"]
    assert vaga.salario == "R$ 3.000,00 a R$ 3.500,00"
    assert vaga.experiencia == "Entre 3 e 5 anos"
    assert vaga.escolaridade == "Ensino Superior"
    assert vaga.modalidade == "Home office"
    assert vagas["12149951"].localizacao == "São Paulo - SP"
    assert vagas["12149951"].data_publicacao.startswith("2026/11/11 06:27")
    assert vagas["12209153"].empresa == "Empresa confidencial"
    assert vagas["12211273"].empresa == "Ânima Educação"  # sem a nota "4,5" ao lado
    assert all(v.empresa for v in vagas.values())
    assert Counter(v.modalidade for v in vagas.values()) == {
        "Híbrido": 8, "Home office": 4, "Presencial": 8,
    }
    assert all(v.descricao and v.senioridade is None for v in vagas.values())


def test_catho_mantem_o_texto_publicado():
    vagas = por_id("catho")
    vaga = vagas["39007304"]
    assert (vaga.qtd_posicoes, vaga.localizacao) == ("5 vagas", "Piracicaba")
    assert vaga.data_publicacao == "Publicada em 26/10"
    assert vagas["39229049"].salario == "R$ 3.675 + 2 benefícios"
    assert vagas["39217274"].empresa == "Empresa Confidencial"
    datas = Counter(v.data_publicacao.split()[0] for v in vagas.values())
    assert datas == {"Publicada": 18, "Atualizada": 2}


def test_gupy_le_card_e_link_solto():
    link = "https://empresa-x.gupy.io/jobs/{}?jobBoardSource=portal"
    html = f"""
    <ul><li><a href="{link.format(1)}">Ver</a><h3>Engenheiro de Dados</h3>
        <span>São Paulo - SP</span><span>Híbrido</span><p>SQL e Python</p></li></ul>
    <div><a href="{link.format(2)}">Analista de Dados</a>
         <a href="{link.format(3)}">Cientista de Dados</a></div>"""
    vagas, invalidos, cards = SCRAPERS["Gupy"].parsear(html)
    assert (invalidos, cards) == (0, 3)
    assert [v.titulo for v in vagas] == [
        "Engenheiro de Dados", "Analista de Dados", "Cientista de Dados",
    ]
    assert vagas[0].link == "https://empresa-x.gupy.io/jobs/1"
    assert (vagas[0].id_externo, vagas[0].localizacao, vagas[0].modalidade) == (
        "1", "São Paulo - SP", "Híbrido",
    )


@pytest.mark.parametrize(
    ("fonte", "html"),
    [
        ("Vagas.com", '<li class="vaga"><span class="emprVaga">X</span></li>'),
        ("InfoJobs", '<div class="js_vacancyLoad"><h2>Sem link</h2></div>'),
        ("Catho", '<li data-offer-item="1"></li>'),
    ],
)
def test_card_sem_titulo_ou_link_e_contado_como_invalido(fonte, html):
    assert SCRAPERS[fonte].parsear(html) == ([], 1, 1)


def test_infojobs_abre_a_lista_de_hoje_no_lugar_da_pagina_2():
    infojobs = SCRAPERS["InfoJobs"]
    assert infojobs._url("analista de dados", 1) == (
        "https://www.infojobs.com.br/empregos.aspx?palabra=analista%20de%20dados"
    )
    assert infojobs._url("analista de dados", 2) == (
        "https://www.infojobs.com.br/vagas-de-emprego-analista+de+dados.aspx?Antiguedad=1"
    )
