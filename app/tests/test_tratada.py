"""Regras de tratada.vagas contra PostgreSQL real."""
from datetime import date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


def dia(numero, hora=21, minuto=0):
    return datetime(2027, 1, numero, hora, minuto, tzinfo=SAO_PAULO)


@pytest.fixture
def coletar(banco):
    """Grava uma coleta. Cada vaga é um dict; o que faltar recebe um valor comum."""

    def gravar(quando, *vagas, fonte="InfoJobs", status="sucesso"):
        execucao = {"run_id": uuid4(), "fonte": fonte, "quando": quando}
        with banco.begin() as conexao:
            conexao.execute(text(
                "INSERT INTO raw.execucoes (run_id, fonte, status, iniciado_em, finalizado_em) "
                "VALUES (:run_id, :fonte, :status, :quando, :quando)"
            ), {**execucao, "status": status})
            for vaga in vagas:
                conexao.execute(text(
                    "INSERT INTO raw.vagas (run_id, coletado_em, fonte, id_externo, link, titulo, "
                    "data_publicacao, html_card, hash_conteudo, versao_scraper) VALUES (:run_id, "
                    ":quando, :fonte, :id_externo, :link, :titulo, :data_publicacao, 'h', 'x', '1')"
                ), {"id_externo": "1", "link": "l1", "titulo": "Analista de Dados",
                    "data_publicacao": None, **vaga, **execucao})

    return gravar


@pytest.fixture
def vagas(banco):
    def ler():
        with banco.connect() as conexao:
            return conexao.execute(
                text("SELECT * FROM tratada.vagas ORDER BY fonte, chave")
            ).mappings().all()

    return ler


def test_varias_coletas_viram_uma_linha_com_o_texto_mais_recente(coletar, vagas):
    coletar(dia(2), {"titulo": "Novo", "link": "l2"})
    coletar(dia(1), {"titulo": "Antigo"})
    coletar(dia(3), {"id_externo": "2", "link": "outra"})
    vaga, _ = vagas()
    assert (vaga["chave"], vaga["titulo"], vaga["link"]) == ("1", "Novo", "l2")
    assert (vaga["primeira_vez_vista"], vaga["ultima_vez_vista"]) == (dia(1), dia(2))
    assert vaga["coletas_em_que_apareceu"] == 2
    assert (vaga["na_ultima_coleta"], vaga["dias_sem_ver"]) == (False, 1)


def test_sem_id_a_chave_e_o_link(coletar, vagas):
    coletar(dia(1), {"id_externo": None, "link": "a"}, {"id_externo": None, "link": "b"})
    coletar(dia(2), {"id_externo": None, "link": "a"})
    assert [(v["chave"], v["coletas_em_que_apareceu"]) for v in vagas()] == [("a", 2), ("b", 1)]


def test_mesmo_id_em_duas_fontes_sao_duas_vagas(coletar, vagas):
    coletar(dia(1), {})
    coletar(dia(5), {}, fonte="Catho")
    # Cada fonte tem a sua referência: a coleta da Catho não envelhece a vaga do InfoJobs.
    assert [(v["fonte"], v["dias_sem_ver"]) for v in vagas()] == [("Catho", 0), ("InfoJobs", 0)]


@pytest.mark.parametrize("status", ["parcial", "falha", "bloqueado", "nao_permitido", "pulada"])
def test_coleta_incompleta_nao_faz_a_vaga_parecer_sumida(coletar, vagas, status):
    coletar(dia(1), {})
    coletar(dia(9), status=status)
    [vaga] = vagas()
    assert (vaga["na_ultima_coleta"], vaga["dias_sem_ver"]) == (True, 0)


@pytest.mark.parametrize("status", ["sucesso", "vazio"])
def test_coleta_completa_sem_a_vaga_conta_os_dias(coletar, vagas, status):
    coletar(dia(1), {})
    coletar(dia(9), status=status)
    [vaga] = vagas()
    assert (vaga["na_ultima_coleta"], vaga["dias_sem_ver"]) == (False, 8)


def test_dias_seguem_o_calendario_de_sao_paulo(coletar, vagas):
    # Às 21:00 já é o dia seguinte em UTC; às 23:50 e 00:10 são dias diferentes aqui.
    coletar(dia(1, 20), {"id_externo": "1", "link": "a"})
    coletar(dia(1, 22), {"id_externo": "2", "link": "b"})
    coletar(dia(1, 23, 50))
    assert [v["dias_sem_ver"] for v in vagas()] == [0, 0]
    coletar(dia(2, 0, 10))
    assert [v["dias_sem_ver"] for v in vagas()] == [1, 1]


def test_vaga_vista_so_em_coleta_parcial(coletar, vagas):
    coletar(dia(1), {}, status="parcial")
    assert [(v["na_ultima_coleta"], v["dias_sem_ver"]) for v in vagas()] == [(None, None)]
    coletar(dia(2))
    coletar(dia(5), {}, status="parcial")  # vista depois da última coleta completa
    assert [(v["na_ultima_coleta"], v["dias_sem_ver"]) for v in vagas()] == [(True, 0)]


@pytest.mark.parametrize(("titulo", "esperado"), [
    ("Cientista De Dados Pleno | Prevenção A Fraudes", True),
    ("DATA ARCHITECT SÊNIOR (GCP)", True),
    ("Bolsista Mestre [Pesquisa Em IA Conversacional E Análise De Voz] ICT ITAÚ", True),
    ("ESPECIALISTA EM INTELIGÊNCIA ARTIFICIAL", True),
    ("Analista De Business Intelligence", True),
    ("Administrador de Database", True),
    ("Engenheiro Ambiental", False),
    ("Auxiliar De Segurança Do Trabalho", False),
    ("Enterprise Mobility Engineer (DWP Mobility)", False),
    ("Guia no Parque Sabiá", False),
    ("Biólogo", False),
])
def test_tema(coletar, vagas, titulo, esperado):
    coletar(dia(1), {"titulo": titulo})
    assert [v["do_tema"] for v in vagas()] == [esperado]


@pytest.mark.parametrize(("fonte", "texto", "esperada"), [
    ("InfoJobs", "2026/12/31 12:59:00", date(2026, 12, 31)),
    ("InfoJobs", "2028/02/29 01:00:00", date(2028, 2, 29)),
    ("InfoJobs", "2027/02/29 01:00:00", None),
    ("InfoJobs", "2026/13/01 01:00:00", None),
    ("InfoJobs", "0000/01/01 01:00:00", None),
    ("InfoJobs", "Hoje", None),
    ("InfoJobs", None, None),
    ("Catho", "Publicada Hoje", None),
])
def test_data_de_publicacao(coletar, vagas, fonte, texto, esperada):
    coletar(dia(1), {"data_publicacao": texto}, fonte=fonte)
    assert [v["publicada_em"] for v in vagas()] == [esperada]
