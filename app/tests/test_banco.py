"""Migrações, raw e coleta completa contra PostgreSQL real, com portal falso."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.scrapers import CathoScraper, InfoJobsScraper, VagasScraper
from app.scrapers.cliente import ClienteColeta
from app.services import pipeline_service
from app.services.pipeline_service import (
    ColetaEmAndamento,
    PipelineService,
    trava_de_execucao,
)
from app.tests.conftest import FIXTURES
from infra.migrate import executar as migrar

pytestmark = pytest.mark.integration


def consultar(engine, sql):
    with engine.connect() as conexao:
        return conexao.execute(text(sql)).all()


# ── Migrações ─────────────────────────────────────────────────────────────


def test_verificar_nao_grava_nada(banco_vazio, capsys):
    assert migrar(banco_vazio, verificar=True) == 0
    assert "001_raw.sql" in capsys.readouterr().out
    assert consultar(banco_vazio, "SELECT to_regclass('public.schema_migrations')") == [(None,)]


def test_segunda_execucao_nao_tem_pendencias(banco, capsys):
    assert migrar(banco) == 0
    assert "Nenhuma migração pendente" in capsys.readouterr().out


def test_migracao_alterada_e_recusada(banco_vazio, tmp_path):
    arquivo = tmp_path / "001_teste.sql"
    arquivo.write_text("SELECT 1")
    assert migrar(banco_vazio, tmp_path) == 0
    arquivo.write_text("SELECT 2")
    assert migrar(banco_vazio, tmp_path) == 1


def test_erro_em_um_arquivo_desfaz_tudo(banco_vazio, tmp_path):
    (tmp_path / "001_boa.sql").write_text("CREATE SCHEMA raw")
    (tmp_path / "002_ruim.sql").write_text("CREATE TABLE raw.x (id tipo_inexistente)")
    with pytest.raises(DBAPIError):
        migrar(banco_vazio, tmp_path)
    assert consultar(banco_vazio, "SELECT to_regnamespace('raw')") == [(None,)]


def test_duas_migracoes_ao_mesmo_tempo(banco_vazio):
    with ThreadPoolExecutor(2) as executor:
        assert list(executor.map(migrar, [banco_vazio] * 2)) == [0, 0]


def test_dados_da_vaga_sao_todos_text(banco):
    tipos = dict(
        consultar(
            banco,
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'raw' AND table_name = 'vagas'",
        )
    )
    controle = {tipos.pop(coluna) for coluna in ("id", "run_id", "coletado_em")}
    assert controle == {"bigint", "uuid", "timestamp with time zone"}
    assert set(tipos.values()) == {"text"}


# ── Coleta completa ───────────────────────────────────────────────────────


@pytest.fixture
def avisos(monkeypatch):
    enviados = []
    monkeypatch.setattr(pipeline_service, "notificar", lambda *aviso: enviados.append(aviso))
    return enviados


@pytest.fixture
def pipeline(banco, portal, esperas, avisos, monkeypatch):
    """Três fontes com os cards reais. O navegador é trocado por uma requisição simples."""

    class ClienteSemNavegador(ClienteColeta):
        def obter_com_navegador(self, url, preparar):
            return self.obter(url)

    monkeypatch.setenv("FONTES_ATIVAS", "Vagas.com,InfoJobs,Catho")
    monkeypatch.setenv("MAX_PAGINAS_POR_FONTE", "1")
    monkeypatch.setattr(VagasScraper, "BASE_URL", f"{portal.url}/vagas/")
    monkeypatch.setattr(InfoJobsScraper, "BASE_URL", f"{portal.url}/infojobs/")
    monkeypatch.setattr(CathoScraper, "BASE_URL", f"{portal.url}/catho")
    return PipelineService(banco, criar_cliente=lambda: ClienteSemNavegador(esperas.append))


def publicar(portal, scraper, arquivo):
    url = scraper._url(scraper.TERMOS_BUSCA[0], 1)
    portal.responder(
        url.removeprefix(portal.url), (FIXTURES / arquivo).read_text(encoding="utf-8")
    )


def publicar_vagas_e_infojobs(portal):
    publicar(portal, VagasScraper, "vagas_com_cards.html")
    publicar(portal, InfoJobsScraper, "infojobs_cards_2026_11.html")


def test_duas_coletas_iguais_dobram_as_linhas(pipeline, portal, banco, avisos):
    publicar_vagas_e_infojobs(portal)
    publicar(portal, CathoScraper, "catho_cards_2026_11.html")

    primeira, segunda = pipeline.executar(), pipeline.executar()

    assert primeira.status == segunda.status == "sucesso"
    assert avisos == []
    por_vaga = consultar(
        banco,
        "SELECT fonte, count(*), count(DISTINCT run_id), count(DISTINCT hash_conteudo) "
        "FROM raw.vagas GROUP BY fonte, link",
    )
    assert Counter(fonte for fonte, *_ in por_vaga) == {"Vagas.com": 28, "InfoJobs": 20, "Catho": 20}
    assert {tuple(contagens) for _, *contagens in por_vaga} == {(2, 2, 1)}
    execucoes = consultar(banco, "SELECT fonte, status, paginas, vagas, erro FROM raw.execucoes")
    assert Counter(map(tuple, execucoes)) == {
        ("Vagas.com", "sucesso", 1, 28, None): 2,
        ("InfoJobs", "sucesso", 1, 20, None): 2,
        ("Catho", "sucesso", 1, 20, None): 2,
    }


def test_texto_gravado_e_igual_ao_lido_do_html(pipeline, portal, banco):
    publicar(portal, CathoScraper, "catho_cards_2026_11.html")
    pipeline.executar()
    html = (FIXTURES / "catho_cards_2026_11.html").read_text(encoding="utf-8")
    esperadas, _, _ = CathoScraper.parsear(html, CathoScraper.TERMOS_BUSCA[0])
    with banco.connect() as conexao:
        gravadas = conexao.execute(
            text("SELECT * FROM raw.vagas WHERE fonte = 'Catho' ORDER BY id")
        ).mappings().all()
    assert len(gravadas) == 20
    for esperada, gravada in zip(esperadas, gravadas, strict=True):
        dados = esperada.model_dump()
        assert {campo: gravada[campo] for campo in dados} == dados


def test_fonte_bloqueada_recebe_um_pedido_e_as_outras_seguem(pipeline, portal, banco, avisos):
    publicar_vagas_e_infojobs(portal)
    caminho = CathoScraper._url(CathoScraper.TERMOS_BUSCA[0], 1).removeprefix(portal.url)
    portal.responder(caminho, status=403)

    assert pipeline.executar().status == "parcial"
    assert portal.caminhos().count(caminho) == 1
    assert dict(consultar(banco, "SELECT fonte, status FROM raw.execucoes")) == {
        "Vagas.com": "sucesso", "InfoJobs": "sucesso", "Catho": "bloqueado",
    }
    assert "403" in avisos[0][1]

    segunda = pipeline.executar()
    assert portal.caminhos().count(caminho) == 1  # no mesmo dia não há novo acesso
    assert [e.status for e in segunda.execucoes] == ["sucesso", "sucesso", "pulada"]

    assert pipeline.reativar("catho") == "Catho"
    pipeline.executar()
    assert portal.caminhos().count(caminho) == 2


def test_erro_ao_gravar_nao_deixa_vagas_pela_metade(pipeline, portal, banco):
    publicar_vagas_e_infojobs(portal)
    publicar(portal, CathoScraper, "catho_cards_2026_11.html")
    with banco.begin() as conexao:
        conexao.execute(
            text("ALTER TABLE raw.vagas ADD CHECK (NOT (fonte = 'InfoJobs' AND id_externo = '12208680'))")
        )
    assert pipeline.executar().status == "parcial"
    assert dict(consultar(banco, "SELECT fonte, count(*) FROM raw.vagas GROUP BY fonte")) == {
        "Vagas.com": 28, "Catho": 20,
    }
    [(status, vagas, erro)] = consultar(
        banco, "SELECT status, vagas, erro FROM raw.execucoes WHERE fonte = 'InfoJobs'"
    )
    assert (status, vagas) == ("falha", 0)
    assert "20 vaga(s) não gravada(s)" in erro
    assert "Failing row" not in erro  # o conteúdo das vagas não vai para os avisos


def test_so_uma_coleta_por_vez(pipeline, banco, portal):
    with trava_de_execucao(banco), pytest.raises(ColetaEmAndamento):
        pipeline.executar()
    assert portal.pedidos == []
    with trava_de_execucao(banco):  # a trava anterior foi liberada
        pass


def test_sem_migracao_avisa_antes_de_acessar_portal(pipeline, banco, portal):
    with banco.begin() as conexao:
        conexao.execute(text("DROP SCHEMA raw CASCADE"))
    with pytest.raises(RuntimeError, match=r"infra/migrate\.py"):
        pipeline.executar()
    assert portal.pedidos == []


def test_caractere_nulo_do_html_nao_impede_a_gravacao(pipeline, portal, banco):
    url = InfoJobsScraper._url(InfoJobsScraper.TERMOS_BUSCA[0], 1)
    portal.responder(
        url.removeprefix(portal.url),
        '<div class="js_vacancyLoad" data-href="/v__1.aspx"><h2>Dados</h2><!-- \x00 --></div>',
    )
    pipeline.executar()
    [(titulo, html)] = consultar(banco, "SELECT titulo, html_card FROM raw.vagas")
    assert titulo == "Dados"
    assert "<!--" in html
