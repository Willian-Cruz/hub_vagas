from pydantic import BaseModel, ConfigDict, field_validator


class JobSchema(BaseModel):
    """Vaga como o portal publicou. Cada campo é uma coluna TEXT de raw.vagas.

    Nenhum valor é interpretado: "Publicada Ontem", "Confidencial" e
    "R$ 3.675 + 2 benefícios" ficam assim. Só os espaços repetidos do HTML são
    unidos. Campo que o card não traz é None.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    fonte: str
    link: str
    titulo: str
    html_card: str
    versao_scraper: str
    termo_busca: str | None = None
    id_externo: str | None = None
    empresa: str | None = None
    senioridade: str | None = None
    localizacao: str | None = None
    descricao: str | None = None
    salario: str | None = None
    modalidade: str | None = None
    experiencia: str | None = None
    escolaridade: str | None = None
    qtd_posicoes: str | None = None
    data_publicacao: str | None = None

    @field_validator("fonte", "link", "titulo", "html_card", "versao_scraper")
    @classmethod
    def _nao_vazio(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("campo obrigatório não pode ser vazio")
        return valor
