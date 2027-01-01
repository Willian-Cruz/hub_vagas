"""Base dos testes: ambiente limpo, portal falso local e banco de teste."""
import os
import tempfile
import threading
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Antes de importar o app, para os testes não escreverem em logs/.
os.environ["HUB_VAGAS_LOG_DIR"] = tempfile.mkdtemp(prefix="hub_vagas_logs_")

import pytest
from sqlalchemy import create_engine, text

from app.scrapers.cliente import ClienteColeta
from infra.migrate import executar as migrar

FIXTURES = Path(__file__).parent / "fixtures"
VARIAVEIS = (
    "DATABASE_URL", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DB_NAME", "DB_SSLMODE",
    "FONTES_ATIVAS", "MAX_PAGINAS_POR_FONTE", "NOTIFICACAO_WEBHOOK_URL", "SMTP_HOST",
    "HEALTHCHECK_URL", "BACKUP_DIR",
)


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch):
    """O .env de quem roda os testes não pode influenciar nem ser usado por eles."""
    for variavel in VARIAVEIS:
        monkeypatch.delenv(variavel, raising=False)


class PortalFalso:
    """Servidor HTTP local. Cada caminho responde em ordem; a última resposta se repete."""

    def __init__(self):
        self.respostas = defaultdict(deque)
        self.pedidos: list[tuple[str, str]] = []  # (caminho com parâmetros, User-Agent)
        portal = self

        class Tratador(BaseHTTPRequestHandler):
            def do_GET(self):
                portal.pedidos.append((self.path, self.headers.get("User-Agent")))
                fila = portal.respostas.get(self.path)
                if not fila:
                    status, corpo, cabecalhos = 404, "", {}
                else:
                    status, corpo, cabecalhos = fila.popleft() if len(fila) > 1 else fila[0]
                conteudo = corpo.encode()
                self.send_response(status)
                for nome, valor in {
                    "Content-Type": "text/html; charset=utf-8", **cabecalhos
                }.items():
                    self.send_header(nome, valor)
                self.send_header("Content-Length", str(len(conteudo)))
                self.end_headers()
                self.wfile.write(conteudo)

            def log_message(self, *_args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Tratador)
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()

    def responder(self, caminho: str, corpo: str = "", status: int = 200, **cabecalhos) -> None:
        nomes = {nome.replace("_", "-"): valor for nome, valor in cabecalhos.items()}
        self.respostas[caminho].append((status, corpo, nomes))

    def caminhos(self) -> list[str]:
        """Pedidos recebidos, sem o robots.txt."""
        return [caminho for caminho, _ in self.pedidos if caminho != "/robots.txt"]


@pytest.fixture
def portal():
    falso = PortalFalso()
    yield falso
    falso.servidor.shutdown()
    falso.servidor.server_close()


@pytest.fixture
def esperas():
    """Esperas pedidas pelo cliente, em segundos. Nos testes ninguém espera de verdade."""
    return []


@pytest.fixture
def cliente(esperas):
    with ClienteColeta(dormir=esperas.append) as novo:
        yield novo


@pytest.fixture(scope="session")
def engine_de_teste():
    url = os.getenv("HUB_VAGAS_TEST_DATABASE_URL")
    if not url:
        # No CI, teste pulado esconderia um problema.
        pular = pytest.fail if os.getenv("CI") else pytest.skip
        pular("defina HUB_VAGAS_TEST_DATABASE_URL com um banco só para testes")
    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def banco_vazio(engine_de_teste):
    """Banco sem nenhuma migração aplicada."""
    with engine_de_teste.begin() as conexao:
        conexao.execute(text("DROP SCHEMA IF EXISTS raw, tratada CASCADE"))
        conexao.execute(text("DROP TABLE IF EXISTS public.schema_migrations"))
    return engine_de_teste


@pytest.fixture
def banco(banco_vazio):
    assert migrar(banco_vazio) == 0
    return banco_vazio
