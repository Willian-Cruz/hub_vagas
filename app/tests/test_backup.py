import stat
import subprocess

import pytest
from sqlalchemy import text

from infra import backup


@pytest.fixture
def sinais(monkeypatch):
    enviados = []
    monkeypatch.setattr(backup, "sinalizar", lambda *sinal: enviados.append(sinal))
    return enviados


def test_guarda_os_30_mais_recentes_e_nao_toca_em_outros_arquivos(tmp_path):
    copias = [tmp_path / f"hub_vagas_2027-01-{dia:02}_060000.dump" for dia in range(1, 32)]
    outros = [tmp_path / "hub_vagas_antes_da_mudanca.dump", tmp_path / "foto.jpg"]
    for arquivo in copias + outros:
        arquivo.touch()
    assert backup.apagar_antigos(tmp_path) == [copias[0]]
    assert sorted(tmp_path.iterdir()) == sorted(copias[1:] + outros)


def test_falha_avisa_nao_deixa_arquivo_e_mantem_as_copias(tmp_path, monkeypatch, sinais):
    anterior = tmp_path / "hub_vagas_2027-01-01_060000.dump"
    anterior.touch()
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:senha_secreta@127.0.0.1:1/x")
    assert backup.main() == 1
    assert list(tmp_path.iterdir()) == [anterior]
    [(sucesso, mensagem)] = sinais
    assert sucesso is False
    assert "senha_secreta" not in mensagem


@pytest.mark.integration
def test_copia_restaura_os_mesmos_dados(banco, tmp_path, monkeypatch, sinais):
    with banco.begin() as conexao:
        conexao.execute(text(
            "INSERT INTO raw.execucoes (run_id, fonte, status, iniciado_em, finalizado_em) "
            "VALUES (gen_random_uuid(), 'Catho', 'sucesso', now(), now())"
        ))
        conexao.execute(text(
            "INSERT INTO raw.vagas (run_id, coletado_em, fonte, link, titulo, html_card, "
            "hash_conteudo, versao_scraper) SELECT run_id, now(), fonte, 'l', 'Ação', 'h', 'x', '1' "
            "FROM raw.execucoes"
        ))
    endereco = banco.url.render_as_string(hide_password=False)
    monkeypatch.setenv("DATABASE_URL", endereco)
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "copias"))
    assert backup.main() == 0
    assert sinais == []
    [copia] = (tmp_path / "copias").iterdir()
    assert stat.S_IMODE(copia.stat().st_mode) == 0o600

    with banco.begin() as conexao:
        conexao.execute(text("DROP SCHEMA raw, tratada CASCADE"))
        conexao.execute(text("DROP TABLE public.schema_migrations"))
    destino = endereco.replace("+psycopg", "")
    subprocess.run(["pg_restore", "--exit-on-error", f"--dbname={destino}", str(copia)], check=True)
    with banco.connect() as conexao:
        for tabela in ("raw.vagas", "tratada.vagas"):
            titulos = conexao.execute(text(f"SELECT titulo FROM {tabela}")).scalars().all()
            assert titulos == ["Ação"]
