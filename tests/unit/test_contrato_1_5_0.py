"""Contrato 1.5.0 (#115): ``type`` próprio ``.../codigo-esgotado`` no 401 dos códigos de 6 dígitos.

Vale em ``auth_confirmar_email`` (implementada, #26), ``auth_verificar_2fa`` e
``auth_redefinir_senha`` (só contrato até a #36). O status continua 401, para não quebrar quem
trata pelo status (a web da #65/#119). Nenhuma resposta revela se a conta existe: o desafio
fictício (cadastro de conta já existente) responde exatamente como o real.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml
from apoio_auth import CHAVE_CODIGOS_TESTE, CHAVE_JWT_TESTE, SENHA_FORTE, formatar_cpf, gerar_cpf
from fastapi.testclient import TestClient

from seplag_ia.api.erros import tipo_uri
from seplag_ia.api.main import PREFIXO_V1, criar_app
from seplag_ia.core.config import carregar_configuracao
from seplag_ia.core.erros import CodigoEsgotado, NaoAutenticado
from seplag_ia.core.seguranca.tokens import EmissorTokens
from seplag_ia.dominio.autenticacao import (
    MAX_TENTATIVAS_CODIGO,
    MSG_CODIGO_ESGOTADO,
    MSG_CODIGO_INVALIDO,
    NotificadorMemoria,
    RepositorioMemoria,
    ServicoAutenticacao,
)

CONTRATO = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"
OPERACOES_COM_CODIGO = ("auth_confirmar_email", "auth_verificar_2fa", "auth_redefinir_senha")
TIPO_ESGOTADO = "https://seplag-ia.exemplo.gov.br/problemas/codigo-esgotado"
TIPO_NAO_AUTENTICADO = "https://seplag-ia.exemplo.gov.br/problemas/nao-autenticado"
AUTH = PREFIXO_V1 + "/auth"
CPF_EXISTENTE = formatar_cpf(gerar_cpf("529982247"))
CPF_NOVO = formatar_cpf(gerar_cpf("111444777"))
CPF_OUTRO = formatar_cpf(gerar_cpf("222333444"))
ACEITE = {"termo_uso_versao": "1.0", "politica_privacidade_versao": "1.0"}


# ------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def doc() -> dict[str, Any]:
    return yaml.safe_load(CONTRATO.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def por_id(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        op["operationId"]: op
        for item in doc["paths"].values()
        for metodo, op in item.items()
        if metodo in {"get", "post", "put", "patch", "delete"}
    }


def _validador(doc: dict[str, Any], nome: str) -> jsonschema.Draft202012Validator:
    raiz = {"$ref": f"#/components/schemas/{nome}", "components": doc["components"]}
    return jsonschema.Draft202012Validator(
        raiz, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )


def _txt(texto: str) -> str:
    return " ".join(texto.split())


class Relogio:
    def __init__(self) -> None:
        self.agora = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.agora

    def avancar(self, **delta: float) -> None:
        self.agora += timedelta(**delta)


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


@pytest.fixture
def notif() -> NotificadorMemoria:
    return NotificadorMemoria()


@pytest.fixture
def cli(notif: NotificadorMemoria, relogio: Relogio) -> TestClient:
    svc = ServicoAutenticacao(
        repositorio=RepositorioMemoria(),
        notificador=notif,
        emissor=EmissorTokens(CHAVE_JWT_TESTE),
        chave_codigos=CHAVE_CODIGOS_TESTE,
        relogio=relogio,
    )
    return TestClient(criar_app(carregar_configuracao({"AMBIENTE": "teste"}), autenticacao=svc))


def _cadastrar(cli: TestClient, cpf: str, email: str) -> str:
    corpo = {
        "nome": "Pessoa Fictícia",
        "cpf": cpf,
        "email": email,
        "senha": SENHA_FORTE,
        "aceite_termos": ACEITE,
    }
    resp = cli.post(AUTH + "/cadastro", json=corpo)
    assert resp.status_code == 202, resp.text
    return resp.json()["desafio_id"]


def _confirmar(cli: TestClient, desafio_id: str, codigo: str):
    return cli.post(AUTH + "/confirmar-email", json={"desafio_id": desafio_id, "codigo": codigo})


def _errado(certo: str) -> str:
    return f"{(int(certo) + 1) % 10**6:06d}"


# ------------------------------------------------------------------ contrato
def test_versao_1_5_0(doc: dict[str, Any]) -> None:
    versao = tuple(int(x) for x in doc["info"]["version"].split("."))
    assert versao >= (1, 5, 0)
    assert f"Versão do contrato: {doc['info']['version']}" in CONTRATO.read_text(encoding="utf-8")


@pytest.mark.parametrize("operacao", OPERACOES_COM_CODIGO)
def test_operacoes_com_codigo_usam_o_401_de_dois_types(por_id: dict[str, Any], operacao: str) -> None:
    op = por_id[operacao]
    assert op["responses"]["401"] == {"$ref": "#/components/responses/NaoAutenticadoCodigo"}
    descricao = _txt(op["description"])
    assert "codigo-esgotado" in descricao and "nao-autenticado" in descricao
    assert "5 tentativas" in descricao
    assert "item 12" in descricao and "até 5 vezes" in descricao
    assert "1ª tentativa depois de um reenvio" in descricao
    assert "não revelam se a conta existe" in descricao or operacao == "auth_verificar_2fa"


@pytest.mark.parametrize("operacao", OPERACOES_COM_CODIGO)
def test_status_das_operacoes_com_codigo_nao_mudou(por_id: dict[str, Any], operacao: str) -> None:
    """Compatibilidade: nenhum status novo (410/422 para esgotado quebraria quem trata 401)."""
    sucesso = {"auth_verificar_2fa": "200"}.get(operacao, "204")
    assert set(por_id[operacao]["responses"]) == {sucesso, "400", "401", "422", "429", "503"}


def test_outras_operacoes_seguem_com_o_401_generico(por_id: dict[str, Any]) -> None:
    for operacao, op in por_id.items():
        if operacao in OPERACOES_COM_CODIGO or "401" not in op["responses"]:
            continue
        assert op["responses"]["401"] == {"$ref": "#/components/responses/NaoAutenticado"}, operacao


def test_exemplos_validam_e_batem_com_o_dominio(doc: dict[str, Any]) -> None:
    resposta = doc["components"]["responses"]["NaoAutenticadoCodigo"]
    assert "WWW-Authenticate" in resposta["headers"]
    exemplos = resposta["content"]["application/problem+json"]["examples"]
    problema = _validador(doc, "Problema")
    esgotado = _validador(doc, "ProblemaCodigoEsgotado")
    incorreto = exemplos["codigo_incorreto"]["value"]
    vencido = exemplos["codigo_esgotado"]["value"]
    for corpo in (incorreto, vencido):
        assert not list(problema.iter_errors(corpo))
    assert not list(esgotado.iter_errors(vencido))
    assert not esgotado.is_valid(incorreto)
    assert incorreto["type"] == tipo_uri(NaoAutenticado.tipo) == TIPO_NAO_AUTENTICADO
    assert incorreto["detail"] == MSG_CODIGO_INVALIDO
    assert vencido["type"] == tipo_uri(CodigoEsgotado.tipo) == TIPO_ESGOTADO
    assert (vencido["title"], vencido["status"]) == (CodigoEsgotado.titulo, CodigoEsgotado.status)
    assert vencido["detail"] == MSG_CODIGO_ESGOTADO


def test_esgotado_nao_e_outro_status(doc: dict[str, Any]) -> None:
    esgotado = _validador(doc, "ProblemaCodigoEsgotado")
    base = {
        "type": TIPO_ESGOTADO,
        "title": CodigoEsgotado.titulo,
        "correlation_id": "0b8f3c2e-5d1a-4c6b-9e7f-112233445566",
    }
    assert esgotado.is_valid({**base, "status": 401})
    for status in (410, 422, 403):
        assert not esgotado.is_valid({**base, "status": status})


def test_regra_de_compatibilidade_e_decisao_registradas(doc: dict[str, Any]) -> None:
    cabecalho = CONTRATO.read_text(encoding="utf-8").split("openapi: 3.1.0")[0]
    assert "`type` novo de Problema" in _txt(cabecalho)
    descricao = _txt(doc["info"]["description"])
    assert "Código esgotado (1.5.0, #115, RF13/RF14/RF15)" in descricao
    assert "Status, corpo e cabeçalhos não revelam se a conta existe" in descricao
    assert "nunca revela se a conta" not in CONTRATO.read_text(encoding="utf-8")
    assert "até 5 vezes por desafio" in descricao
    assert "`expira_em` **original**" in descricao and "nunca pelo do 202 do reenvio" in descricao
    assert "Esgotado logo na 1ª tentativa depois de um reenvio" in descricao
    assert "nunca troca a senha" in descricao and "usa a recuperação" in descricao
    assert "docs/seguranca/ameacas.md" in descricao
    assert (Path(__file__).resolve().parents[2] / "docs" / "seguranca" / "ameacas.md").is_file()
    tipo = _txt(doc["components"]["schemas"]["Problema"]["properties"]["type"]["description"])
    assert "Lista aberta" in tipo


def test_problema_codigo_esgotado_e_documental(doc: dict[str, Any]) -> None:
    """O schema não é referenciado por nenhuma resposta (o 401 segue em `Problema`) e diz isso."""
    descricao = _txt(doc["components"]["schemas"]["ProblemaCodigoEsgotado"]["description"])
    assert "Schema **documental**" in descricao and "validado por teste" in descricao

    def refs(no: Any) -> list[str]:
        if isinstance(no, dict):
            return [no["$ref"]] * ("$ref" in no) + [r for v in no.values() for r in refs(v)]
        if isinstance(no, list):
            return [r for v in no for r in refs(v)]
        return []

    usados = refs(doc["paths"]) + refs(doc["components"]["responses"])
    assert "#/components/schemas/Problema" in usados
    assert "#/components/schemas/ProblemaCodigoEsgotado" not in usados


# ------------------------------------------------------------------ API (auth_confirmar_email)
def test_api_quatro_erros_401_nao_autenticado_e_o_quinto_esgotado(cli, notif, doc) -> None:
    desafio_id = _cadastrar(cli, CPF_NOVO, "nova@exemplo.gov.br")
    certo = notif.ultimo_codigo(desafio_id)
    for _ in range(MAX_TENTATIVAS_CODIGO - 1):
        resp = _confirmar(cli, desafio_id, _errado(certo))
        assert resp.status_code == 401 and resp.json()["type"] == TIPO_NAO_AUTENTICADO
    resp = _confirmar(cli, desafio_id, _errado(certo))
    assert resp.status_code == 401
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.headers["WWW-Authenticate"] == "Bearer"
    assert not list(_validador(doc, "ProblemaCodigoEsgotado").iter_errors(resp.json()))
    assert resp.json()["detail"] == MSG_CODIGO_ESGOTADO
    resp = _confirmar(cli, desafio_id, certo)  # nem o certo vale mais
    assert (resp.status_code, resp.json()["type"]) == (401, TIPO_ESGOTADO)


def test_api_vencido_e_esgotado(cli, notif, relogio) -> None:
    desafio_id = _cadastrar(cli, CPF_NOVO, "nova@exemplo.gov.br")
    relogio.avancar(minutes=10)
    resp = _confirmar(cli, desafio_id, notif.ultimo_codigo(desafio_id))
    assert (resp.status_code, resp.json()["type"]) == (401, TIPO_ESGOTADO)


def test_api_esgotado_por_tentativas_sai_com_o_reenvio(cli, notif, relogio) -> None:
    desafio_id = _cadastrar(cli, CPF_NOVO, "nova@exemplo.gov.br")
    certo = notif.ultimo_codigo(desafio_id)
    for _ in range(MAX_TENTATIVAS_CODIGO):
        resp = _confirmar(cli, desafio_id, _errado(certo))
    assert resp.json()["type"] == TIPO_ESGOTADO
    relogio.avancar(seconds=61)
    assert cli.post(AUTH + "/codigo/reenvio", json={"desafio_id": desafio_id}).status_code == 202
    assert _confirmar(cli, desafio_id, notif.ultimo_codigo(desafio_id)).status_code == 204


def test_api_vencido_nao_renova_no_reenvio_mas_o_recadastro_manda_outro(cli, notif, relogio) -> None:
    """Como o contrato descreve: vencido, o reenvio não renova; o recadastro da pendente renova."""
    desafio_id = _cadastrar(cli, CPF_NOVO, "nova@exemplo.gov.br")
    relogio.avancar(minutes=10)
    enviados = len(notif.codigos)
    assert cli.post(AUTH + "/codigo/reenvio", json={"desafio_id": desafio_id}).status_code == 202
    assert len(notif.codigos) == enviados
    assert _confirmar(cli, desafio_id, notif.ultimo_codigo(desafio_id)).json()["type"] == TIPO_ESGOTADO
    novo = _cadastrar(cli, CPF_NOVO, "nova@exemplo.gov.br")
    assert _confirmar(cli, novo, notif.ultimo_codigo(novo)).status_code == 204


def test_api_desafio_desconhecido_e_nao_autenticado(cli) -> None:
    resp = _confirmar(cli, "00000000-0000-4000-8000-000000000000", "123456")
    assert (resp.status_code, resp.json()["type"]) == (401, TIPO_NAO_AUTENTICADO)


def _forma(resp) -> tuple:
    """Tudo o que o cliente vê, menos o que muda a cada requisição (``correlation_id``)."""
    corpo = dict(resp.json()) if resp.content else {}
    corpo.pop("correlation_id", None)
    cabecalhos = {k.lower() for k in resp.headers} - {"x-correlation-id", "content-length"}
    return (
        resp.status_code,
        tuple(sorted(corpo.items())),
        tuple(sorted(cabecalhos)),
        resp.headers.get("www-authenticate"),
    )


def _roteiro(cli: TestClient, relogio: Relogio, desafio_id: str, errado) -> list[tuple]:
    passos = [_confirmar(cli, desafio_id, errado()) for _ in range(MAX_TENTATIVAS_CODIGO + 1)]
    relogio.avancar(seconds=61)
    passos.append(cli.post(AUTH + "/codigo/reenvio", json={"desafio_id": desafio_id}))
    passos.append(_confirmar(cli, desafio_id, errado()))
    relogio.avancar(minutes=10)
    passos.append(_confirmar(cli, desafio_id, errado()))
    formas = []
    for resp in passos:
        if resp.status_code == 202:  # reenvio: datas iguais pelo relógio; o id é o do próprio desafio
            corpo = resp.json()
            formas.append((202, corpo["expira_em"], corpo["reenvio_disponivel_em"]))
        else:
            formas.append(_forma(resp))
    return formas


@pytest.mark.parametrize(
    ("cpf_repetido", "email_repetido"),
    [
        (CPF_EXISTENTE, "outra.pessoa@exemplo.gov.br"),
        (CPF_OUTRO, "maria.ficticia@exemplo.gov.br"),
    ],
    ids=["cpf_repetido_email_novo", "email_repetido_cpf_novo"],
)
def test_nenhuma_resposta_revela_se_a_conta_existe(cli, notif, relogio, cpf_repetido, email_repetido) -> None:
    """Conta já cadastrada (desafio fictício) x conta nova (real): mesmas respostas, passo a passo.

    Cobre código errado, a 5ª tentativa, depois do esgotado, o reenvio e o vencido. Só existem
    duas formas de 401, e o fictício nunca produz uma terceira. Status, corpo e cabeçalhos são
    iguais; os riscos residuais (tempo, canal por fora) estão em docs/seguranca/ameacas.md.
    """
    existente = _cadastrar(cli, CPF_EXISTENTE, "maria.ficticia@exemplo.gov.br")
    assert _confirmar(cli, existente, notif.ultimo_codigo(existente)).status_code == 204
    inicio = relogio.agora
    ficticio = _cadastrar(cli, cpf_repetido, email_repetido)
    assert ficticio not in {c["desafio_id"] for c in notif.codigos}  # nenhum código enviado
    real = _cadastrar(cli, CPF_NOVO, "joao.ficticio@exemplo.gov.br")
    enviados = len(notif.codigos)

    do_ficticio = _roteiro(cli, relogio, ficticio, lambda: "123456")
    relogio.agora = inicio
    do_real = _roteiro(cli, relogio, real, lambda: _errado(notif.ultimo_codigo(real)))

    assert do_ficticio == do_real
    tipos = [dict(f[1])["type"] for f in do_real if f[0] == 401]
    assert set(tipos) == {TIPO_NAO_AUTENTICADO, TIPO_ESGOTADO}
    assert tipos == [TIPO_NAO_AUTENTICADO] * 4 + [TIPO_ESGOTADO] * 2 + [TIPO_NAO_AUTENTICADO, TIPO_ESGOTADO]
    assert len(notif.codigos) == enviados + 1  # só o reenvio do real mandou e-mail
