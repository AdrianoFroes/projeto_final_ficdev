"""`web/cliente_api.py`: MOCK válido contra o contracts/openapi.yaml, erros RFC 7807 e sessão.

Sem rede: o cliente HTTP usa `httpx.MockTransport`.
"""

import json
import logging
from pathlib import Path

import httpx
import pytest
import yaml
from cliente_api import (
    PERFIS,
    ClienteHttp,
    ClienteMock,
    ErroApi,
    criar_cliente,
    modo_mock,
)
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

RAIZ = Path(__file__).resolve().parents[3]
CORRELACAO = "0b8f3c2e-5d1a-4c6b-9e7f-112233445566"
PREFIXO = "https://seplag-ia.exemplo.gov.br/problemas/"


# ------------------------------------------------------------------ validação contra o contrato
@pytest.fixture(scope="module")
def contrato() -> Registry:
    documento = yaml.safe_load((RAIZ / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
    recurso = Resource.from_contents(documento, default_specification=DRAFT202012)
    return Registry().with_resource("urn:openapi", recurso)


def validar(contrato: Registry, instancia, ponteiro: str) -> None:
    validador = Draft202012Validator(
        {"$ref": f"urn:openapi#{ponteiro}"},
        registry=contrato,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    validador.validate(instancia)


def schema(nome: str) -> str:
    return f"/components/schemas/{nome}"


RESPOSTA_NOTIFICACOES = "/paths/~1v1~1notificacoes/get/responses/200/content/application~1json/schema"
RESPOSTA_SERVICOS = "/paths/~1v1~1servicos/get/responses/200/content/application~1json/schema"


@pytest.mark.parametrize("perfil", PERFIS)
def test_mock_auth_eu_valido_contra_usuario_sessao(contrato, perfil):
    tokens = ClienteMock.entrar_como(perfil)
    validar(contrato, tokens, schema("Tokens"))
    usuario = ClienteMock(tokens).auth_eu()
    validar(contrato, usuario, schema("UsuarioSessao"))
    assert usuario["papeis"] == [perfil]
    assert usuario["email_mascarado"].endswith("@exemplo.gov.br")
    assert "***" in usuario["email_mascarado"]


@pytest.mark.parametrize("perfil", PERFIS)
def test_mock_notificacoes_valido_contra_resposta_do_contrato(contrato, perfil):
    cliente = ClienteMock(ClienteMock.entrar_como(perfil))
    pagina = cliente.listar_notificacoes()
    validar(contrato, pagina, RESPOSTA_NOTIFICACOES)
    nao_lidas = cliente.listar_notificacoes(nao_lidas=True, por_pagina=1)
    validar(contrato, nao_lidas, RESPOSTA_NOTIFICACOES)
    assert len(nao_lidas["itens"]) == 1
    assert cliente.contar_notificacoes_nao_lidas() == pagina["nao_lidas"] == nao_lidas["total"]


def test_mock_servicos_valido_e_com_os_rotulos_do_catalogo(contrato):
    servicos = ClienteMock().listar_servicos()
    validar(contrato, servicos, RESPOSTA_SERVICOS)
    assert {s["codigo"]: s["tag"] for s in servicos} == {
        "SEP01": "Concursos",
        "SEP02": "Posse",
        "SEP03": "Remuneração",
        "SEP04": "Holerite",
        "SEP05": "Rendimentos",
        "SEP06": "Progressão",
        "SEP07": "Licenças",
        "SEP08": "Consignação",
        "SEP09": "Cadastro",
        "SEP10": "Andamento",
        "GERAL": "Geral",
    }


def test_mock_devolve_copia(contrato):
    cliente = ClienteMock()
    cliente.listar_servicos()[0]["tag"] = "alterado"
    assert cliente.listar_servicos()[0]["tag"] == "Concursos"


def test_permissoes_do_mock_estao_no_catalogo_do_contrato():
    documento = yaml.safe_load((RAIZ / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
    catalogo = set(documento["x-catalogo-permissoes"]) - {"publico", "cron"}
    usuarios = json.loads((RAIZ / "web" / "mock" / "usuarios.json").read_text(encoding="utf-8"))
    for perfil in PERFIS:
        assert set(usuarios[perfil]["permissoes"]) <= catalogo


def test_mock_sem_token_ou_com_token_estranho_responde_401():
    for tokens in (None, {"access_token": "mock-acesso-chefe"}):
        with pytest.raises(ErroApi) as erro:
            ClienteMock(tokens).auth_eu()
        assert erro.value.status == 401
        assert erro.value.tipo_curto == "nao-autenticado"


def test_mock_entrar_como_perfil_desconhecido():
    with pytest.raises(ValueError):
        ClienteMock.entrar_como("superusuario")


def test_mock_registra_correlation_id():
    vistos: list[str] = []
    ClienteMock(ao_registrar_correlacao=vistos.append).listar_servicos()
    assert len(vistos) == 1
    assert len(vistos[0]) == 36


# ------------------------------------------------------------------ fábrica e MOCK
@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("1", True),
        ("1 ", True),
        ("0", False),
        ("true", False),
        ("yes", False),
        (" ", False),
        ("01", False),
        ("", False),
    ],
)
def test_modo_mock_so_com_1(valor, esperado):
    assert modo_mock({"MOCK": valor}) is esperado


def test_modo_mock_sem_variavel():
    assert not modo_mock({})


def test_criar_cliente_escolhe_pelo_ambiente():
    assert isinstance(criar_cliente(ambiente={"MOCK": "1"}), ClienteMock)
    http = criar_cliente(ambiente={"API_URL": "https://api.exemplo.gov.br/"})
    assert isinstance(http, ClienteHttp)
    assert http._url_base == "https://api.exemplo.gov.br"
    assert criar_cliente(ambiente={})._url_base == "http://localhost:8000"


# ------------------------------------------------------------------ cliente HTTP
TOKENS = {
    "access_token": "token-de-acesso-ficticio",
    "token_type": "Bearer",
    "expires_in": 900,
    "refresh_token": "r" * 40,
    "refresh_expires_in": 604800,
}
USUARIO = {
    "id": "00000000-0000-4000-8000-000000000001",
    "nome_exibicao": "Pessoa Ficticia de Teste",
    "papeis": ["solicitante"],
    "permissoes": ["conta:propria"],
}


def problema(status: int, tipo: str, **extras) -> httpx.Response:
    corpo = {
        "type": f"{PREFIXO}{tipo}",
        "title": tipo,
        "status": status,
        "detail": "Detalhe da API.",
        "correlation_id": CORRELACAO,
        **extras,
    }
    return httpx.Response(
        status,
        json=corpo,
        headers={"Content-Type": "application/problem+json", "X-Correlation-ID": CORRELACAO},
    )


def cliente_http(rota, **kwargs) -> ClienteHttp:
    return ClienteHttp(
        "http://api.teste", kwargs.pop("tokens", TOKENS), transporte=httpx.MockTransport(rota), **kwargs
    )


def test_http_envia_token_e_correlation_id_e_le_json():
    pedidos: list[httpx.Request] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(200, json=USUARIO)

    assert cliente_http(rota).auth_eu() == USUARIO
    assert pedidos[0].headers["Authorization"] == "Bearer token-de-acesso-ficticio"
    assert len(pedidos[0].headers["X-Correlation-ID"]) == 36
    assert pedidos[0].url.path == "/v1/auth/eu"


def test_http_catalogo_e_publico_sem_token():
    pedidos: list[httpx.Request] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(200, json=[])

    assert cliente_http(rota).listar_servicos() == []
    assert "Authorization" not in pedidos[0].headers


def test_http_sino_pede_so_nao_lidas_com_uma_por_pagina():
    def rota(pedido: httpx.Request) -> httpx.Response:
        assert dict(pedido.url.params) == {"nao_lidas": "true", "pagina": "1", "por_pagina": "1"}
        return httpx.Response(
            200, json={"itens": [], "total": 4, "pagina": 1, "por_pagina": 1, "nao_lidas": 4}
        )

    assert cliente_http(rota).contar_notificacoes_nao_lidas() == 4


def test_http_erro_7807_vira_excecao_tipada(contrato):
    resposta = problema(403, "sem-permissao", permissao="minuta:aprovar")
    validar(contrato, resposta.json(), schema("Problema"))
    with pytest.raises(ErroApi) as erro:
        cliente_http(lambda _: resposta).auth_eu()
    e = erro.value
    assert (e.status, e.type, e.title, e.detail, e.correlation_id) == (
        403,
        f"{PREFIXO}sem-permissao",
        "sem-permissao",
        "Detalhe da API.",
        CORRELACAO,
    )
    assert e.tipo_curto == "sem-permissao"
    assert e.extras == {"permissao": "minuta:aprovar"}
    assert e.mensagem_amigavel == "Você não tem acesso a esta área. Se precisar, fale com o administrador."
    assert "minuta:aprovar" not in e.mensagem_amigavel  # nunca mostra a permissão técnica
    assert not e.tecnico


def test_http_422_guarda_erros_por_campo():
    resposta = problema(422, "validacao", erros=[{"campo": "descricao", "mensagem": "Curta demais."}])
    with pytest.raises(ErroApi) as erro:
        cliente_http(lambda _: resposta).listar_notificacoes()
    assert erro.value.erros == [{"campo": "descricao", "mensagem": "Curta demais."}]
    assert erro.value.mensagem_amigavel == "Detalhe da API."


def test_http_429_le_retry_after():
    resposta = problema(429, "muitas-requisicoes")
    resposta.headers["Retry-After"] = "30"
    with pytest.raises(ErroApi) as erro:
        cliente_http(lambda _: resposta).auth_eu()
    assert erro.value.retry_after == 30
    assert erro.value.mensagem_amigavel == "Muitas tentativas seguidas. Tente de novo em 30 segundos."


def test_http_413_da_vercel_sem_corpo_usa_o_correlation_id_enviado():
    enviados: list[str] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        enviados.append(pedido.headers["X-Correlation-ID"])
        return httpx.Response(413, text="FUNCTION_PAYLOAD_TOO_LARGE")

    with pytest.raises(ErroApi) as erro:
        cliente_http(rota).auth_eu()
    assert erro.value.status == 413
    assert erro.value.type == "about:blank"
    assert erro.value.correlation_id == enviados[0]
    assert "4 MB" in erro.value.mensagem_amigavel


def test_http_5xx_e_tecnico_com_codigo_para_suporte():
    with pytest.raises(ErroApi) as erro:
        cliente_http(lambda _: problema(500, "erro-interno")).auth_eu()
    assert erro.value.tecnico
    assert erro.value.codigo_suporte == "0b8f3c2e"
    assert erro.value.mensagem_amigavel.startswith("Não conseguimos falar com o servidor agora.")


def test_http_sem_conexao_vira_status_0():
    vistos: list[str] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusada", request=pedido)

    with pytest.raises(ErroApi) as erro:
        cliente_http(rota, ao_registrar_correlacao=vistos.append).listar_servicos()
    assert erro.value.status == 0
    assert erro.value.tecnico
    assert erro.value.correlation_id == vistos[0]
    assert len(erro.value.codigo_suporte) == 8


def test_http_401_renova_o_token_uma_vez_e_repete():
    novos = {**TOKENS, "access_token": "token-novo", "refresh_token": "n" * 40}
    renovados: list = []
    chamadas: list[str] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        chamadas.append(f"{pedido.url.path} {pedido.headers.get('Authorization', '-')}")
        if pedido.url.path == "/v1/auth/refresh":
            assert json.loads(pedido.content) == {"refresh_token": "r" * 40}
            return httpx.Response(200, json=novos)
        if pedido.headers.get("Authorization") == "Bearer token-novo":
            return httpx.Response(200, json=USUARIO)
        return problema(401, "nao-autenticado")

    assert cliente_http(rota, ao_renovar_tokens=renovados.append).auth_eu() == USUARIO
    assert chamadas == [
        "/v1/auth/eu Bearer token-de-acesso-ficticio",
        "/v1/auth/refresh -",
        "/v1/auth/eu Bearer token-novo",
    ]
    assert renovados == [novos]


def test_http_401_com_refresh_recusado_encerra_a_sessao():
    renovados: list = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        return problema(401, "nao-autenticado")

    with pytest.raises(ErroApi) as erro:
        cliente_http(rota, ao_renovar_tokens=renovados.append).auth_eu()
    assert erro.value.status == 401
    assert renovados == [None]
    assert "Entre de novo" in erro.value.mensagem_amigavel


def test_http_sair_aceita_204():
    assert cliente_http(lambda _: httpx.Response(204)).sair() is None


def test_log_nunca_tem_token(caplog):
    caplog.set_level(logging.DEBUG, logger="cliente_api")
    cliente_http(lambda _: httpx.Response(200, json=USUARIO)).auth_eu()
    assert caplog.records
    for registro in caplog.records:
        assert "token-de-acesso-ficticio" not in str(registro.__dict__)
        assert "Pessoa Ficticia de Teste" not in str(registro.__dict__)


def test_segregacao_mostra_o_detail_da_api():
    resposta = problema(403, "segregacao-de-funcoes", detail="Outro revisor precisa aprovar.")
    with pytest.raises(ErroApi) as erro:
        cliente_http(lambda _: resposta).auth_eu()
    assert erro.value.mensagem_amigavel == "Outro revisor precisa aprovar."
    assert "não tem acesso" not in erro.value.mensagem_amigavel


def test_segregacao_sem_detail_usa_o_texto_dos_fluxos():
    erro = ErroApi(403, type=f"{PREFIXO}segregacao-de-funcoes", title="Segregação de funções")
    assert erro.mensagem_amigavel == (
        "Quem editou a última versão não pode aprová-la. Peça a outro revisor ou ao gestor."
    )


def test_texto_longo_para_audio():
    erro = ErroApi(422, type=f"{PREFIXO}texto-longo-para-audio", detail="Texto acima do limite.")
    assert erro.mensagem_amigavel == (
        "Esta resposta é longa demais para ouvir. Leia o texto ou use o leitor de tela."
    )


def test_transporte_real_do_httpx_esta_bloqueado_nos_testes():
    # RuntimeError (e não httpx.HTTPError) para o teste quebrar em vez de virar "sem conexão".
    with pytest.raises(RuntimeError, match="teste tentou acessar a rede"):
        ClienteHttp("http://127.0.0.1:9").listar_servicos()
