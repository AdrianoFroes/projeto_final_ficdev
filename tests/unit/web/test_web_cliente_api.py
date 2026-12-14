"""`web/cliente_api.py`: MOCK válido contra o contracts/openapi.yaml, erros RFC 7807 e sessão.

Sem rede: o cliente HTTP usa `httpx.MockTransport`.
"""

import json
import logging
import threading
from pathlib import Path

import httpx
import pytest
import yaml
from cliente_api import (
    PERFIS,
    ClienteHttp,
    ClienteMock,
    ConfiguracaoInvalida,
    ErroApi,
    criar_cliente,
    modo_mock,
    url_da_api,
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
    for servico in servicos:
        validar(contrato, servico, schema("Servico"))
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


def test_mock_descricao_e_a_do_catalogo_do_dominio_e_sem_perguntas_inventadas():
    dominio = json.loads((RAIZ / "config" / "dominio" / "servicos.json").read_text(encoding="utf-8"))
    descricoes = {s["codigo"]: s["descricao"] for s in dominio["servicos"]}
    for servico in ClienteMock().listar_servicos():
        assert servico["descricao"] == descricoes[servico["codigo"]]
        assert servico["perguntas_exemplo"] == []


@pytest.mark.parametrize(
    "url",
    ["http://localhost:8000", "http://127.0.0.1:8000/", "https://api.exemplo.gov.br", "https://localhost"],
)
def test_api_url_aceita_https_ou_local(url):
    assert url_da_api({"API_URL": url}) == url


@pytest.mark.parametrize(
    "url", ["http://api.exemplo.gov.br", "http://10.0.0.5:8000", "ftp://api.exemplo.gov.br", "api.exemplo"]
)
def test_api_url_sem_https_fora_do_local_e_recusada(url):
    with pytest.raises(ConfiguracaoInvalida):
        url_da_api({"API_URL": url})
    with pytest.raises(ConfiguracaoInvalida):
        criar_cliente(ambiente={"API_URL": url})


def test_mock_e_recusado_em_producao():
    with pytest.raises(ConfiguracaoInvalida):
        modo_mock({"MOCK": "1", "AMBIENTE": "producao"})
    with pytest.raises(ConfiguracaoInvalida):
        criar_cliente(ambiente={"MOCK": "1", "AMBIENTE": " Producao "})
    assert modo_mock({"MOCK": "1", "AMBIENTE": "desenvolvimento"})
    assert not modo_mock({"MOCK": "0", "AMBIENTE": "producao"})


def test_criar_cliente_le_os_tokens_a_cada_chamada():
    sessao = Sessao(None)
    pedidos: list[httpx.Request] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(200, json=USUARIO)

    cliente = criar_cliente(sessao.obter, guardar_tokens=sessao.guardar, ambiente={})
    cliente._transporte = httpx.MockTransport(rota)
    sessao.tokens = TOKENS  # login depois de o cliente existir
    cliente.auth_eu()
    assert pedidos[0].headers["Authorization"] == "Bearer token-de-acesso-ficticio"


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


class Sessao:
    """Imita o `st.session_state`: os clientes leem e gravam os tokens aqui."""

    def __init__(self, tokens=TOKENS) -> None:
        self.tokens = tokens
        self.gravados: list = []
        self.trava = threading.Lock()

    def obter(self):
        return self.tokens

    def guardar(self, tokens) -> None:
        self.gravados.append(tokens)
        self.tokens = tokens


def cliente_http(rota, sessao: Sessao | None = None, **kwargs) -> ClienteHttp:
    sessao = sessao or Sessao()
    return ClienteHttp(
        "http://api.teste",
        sessao.obter,
        guardar_tokens=sessao.guardar,
        trava=sessao.trava,
        transporte=httpx.MockTransport(rota),
        **kwargs,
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


NOVOS = {**TOKENS, "access_token": "token-novo", "refresh_token": "n" * 40}


def test_http_401_renova_o_token_uma_vez_e_repete():
    novos = NOVOS
    sessao = Sessao()
    chamadas: list[str] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        chamadas.append(f"{pedido.url.path} {pedido.headers.get('Authorization', '-')}")
        if pedido.url.path == "/v1/auth/refresh":
            assert json.loads(pedido.content) == {"refresh_token": "r" * 40}
            return httpx.Response(200, json=novos)
        if pedido.headers.get("Authorization") == "Bearer token-novo":
            return httpx.Response(200, json=USUARIO)
        return problema(401, "nao-autenticado")

    assert cliente_http(rota, sessao).auth_eu() == USUARIO
    assert chamadas == [
        "/v1/auth/eu Bearer token-de-acesso-ficticio",
        "/v1/auth/refresh -",
        "/v1/auth/eu Bearer token-novo",
    ]
    assert sessao.gravados == [novos]
    assert sessao.tokens == novos


def _rota_refresh(resposta_refresh):
    """Rota com 401 em `/v1/auth/eu` e `resposta_refresh` (Response ou exceção) no refresh."""

    def rota(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.path == "/v1/auth/refresh":
            if isinstance(resposta_refresh, Exception):
                raise resposta_refresh
            return resposta_refresh
        return problema(401, "nao-autenticado")

    return rota


@pytest.mark.parametrize(
    "resposta_refresh",
    [
        problema(401, "nao-autenticado"),
        problema(400, "refresh-invalido"),
        problema(422, "validacao"),
        httpx.Response(200, json={"access_token": "so-o-acesso", "token_type": "Bearer"}),
        httpx.Response(200, json={**NOVOS, "refresh_token": ""}),
        httpx.Response(200, text="nao e json"),
    ],
    ids=["401", "400", "422", "200-sem-chaves", "200-refresh-vazio", "200-sem-json"],
)
def test_http_refresh_recusado_ou_invalido_encerra_a_sessao(resposta_refresh):
    sessao = Sessao()
    with pytest.raises(ErroApi) as erro:
        cliente_http(_rota_refresh(resposta_refresh), sessao).auth_eu()
    assert erro.value.status == 401
    assert sessao.gravados == [None]
    assert sessao.tokens is None
    assert "Entre de novo" in erro.value.mensagem_amigavel


@pytest.mark.parametrize(
    ("resposta_refresh", "status"),
    [
        (problema(503, "servico-indisponivel"), 503),
        (problema(429, "muitas-requisicoes"), 429),
        (problema(500, "erro-interno"), 500),
        (httpx.Response(502, text="Bad Gateway"), 502),
        (httpx.ConnectError("recusada"), 0),
        (httpx.ReadTimeout("demorou"), 0),
    ],
    ids=["503", "429", "500", "502-sem-corpo", "sem-conexao", "timeout"],
)
def test_http_refresh_com_falha_passageira_mantem_os_tokens(resposta_refresh, status):
    sessao = Sessao()
    with pytest.raises(ErroApi) as erro:
        cliente_http(_rota_refresh(resposta_refresh), sessao).auth_eu()
    assert erro.value.status == status
    assert sessao.gravados == []
    assert sessao.tokens == TOKENS


def test_http_refresh_503_no_login_mostra_login_indisponivel():
    sessao = Sessao()
    with pytest.raises(ErroApi) as erro:
        cliente_http(_rota_refresh(problema(503, "servico-indisponivel")), sessao).auth_eu()
    assert erro.value.mensagem_amigavel == "Login temporariamente indisponível. Tente de novo mais tarde."


def test_http_sem_tokens_na_sessao_nao_tenta_refresh():
    chamadas: list[str] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        chamadas.append(pedido.url.path)
        return problema(401, "nao-autenticado")

    with pytest.raises(ErroApi):
        cliente_http(rota, Sessao(None)).auth_eu()
    assert chamadas == ["/v1/auth/eu"]


def test_http_outro_cliente_ja_renovou_usa_os_tokens_novos_sem_refresh():
    sessao = Sessao()
    chamadas: list[str] = []

    def rota(pedido: httpx.Request) -> httpx.Response:
        chamadas.append(f"{pedido.url.path} {pedido.headers.get('Authorization', '-')}")
        if pedido.headers.get("Authorization") == "Bearer token-novo":
            return httpx.Response(200, json=USUARIO)
        sessao.tokens = NOVOS  # outro cliente renovou enquanto esta chamada estava no ar
        return problema(401, "nao-autenticado")

    assert cliente_http(rota, sessao).auth_eu() == USUARIO
    assert chamadas == ["/v1/auth/eu Bearer token-de-acesso-ficticio", "/v1/auth/eu Bearer token-novo"]


def test_http_dois_clientes_da_mesma_sessao_fazem_um_unico_refresh():
    sessao = Sessao()
    barreira = threading.Barrier(2, timeout=5)
    refreshes: list[str] = []
    contador = threading.Lock()

    def rota(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.path == "/v1/auth/refresh":
            with contador:
                refreshes.append(json.loads(pedido.content)["refresh_token"])
            return httpx.Response(200, json=NOVOS)
        if pedido.headers.get("Authorization") == "Bearer token-novo":
            return httpx.Response(200, json=USUARIO)
        barreira.wait()  # os dois recebem 401 com o token antigo antes de qualquer refresh
        return problema(401, "nao-autenticado")

    clientes = [cliente_http(rota, sessao), cliente_http(rota, sessao)]
    resultados: list = []
    falhas: list[BaseException] = []

    def chamar(cliente: ClienteHttp) -> None:
        try:
            resultados.append(cliente.auth_eu())
        except BaseException as erro:  # a falha da thread aparece no assert abaixo
            falhas.append(erro)

    threads = [threading.Thread(target=chamar, args=(c,)) for c in clientes]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert falhas == []
    assert resultados == [USUARIO, USUARIO]
    assert refreshes == ["r" * 40]  # UM único POST de refresh, com o refresh original
    assert sessao.gravados == [NOVOS]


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


def test_servico_indisponivel_vem_antes_do_texto_tecnico():
    tipo = f"{PREFIXO}servico-indisponivel"
    no_login = ErroApi(503, type=tipo, caminho="/v1/auth/login")
    outra_tela = ErroApi(503, type=tipo, caminho="/v1/servicos")
    assert no_login.tecnico and outra_tela.tecnico  # continua mostrando o código para suporte
    assert no_login.mensagem_amigavel == "Login temporariamente indisponível. Tente de novo mais tarde."
    assert outra_tela.mensagem_amigavel == (
        "Este serviço está temporariamente indisponível. Tente de novo mais tarde."
    )
    # 503 sem o `type` do contrato continua com o texto técnico
    assert ErroApi(503, caminho="/v1/auth/login").mensagem_amigavel.startswith("Não conseguimos")


def test_http_503_no_auth_guarda_o_caminho(contrato):
    resposta = problema(503, "servico-indisponivel")
    validar(contrato, resposta.json(), schema("Problema"))
    with pytest.raises(ErroApi) as erro:
        cliente_http(lambda _: resposta).auth_eu()
    assert erro.value.caminho == "/v1/auth/eu"
    assert erro.value.mensagem_amigavel == "Login temporariamente indisponível. Tente de novo mais tarde."


def test_409_versao_desatualizada_usa_o_texto_dos_fluxos(contrato):
    resposta = problema(409, "versao-desatualizada", versao_atual=4)
    validar(contrato, resposta.json(), schema("Problema"))
    with pytest.raises(ErroApi) as erro:
        cliente_http(lambda _: resposta).auth_eu()
    assert erro.value.extras == {"versao_atual": 4}
    assert erro.value.mensagem_amigavel == (
        "Alguém salvou uma versão nova enquanto você editava. Seu texto foi mantido aqui."
    )


def test_tipos_de_problema_da_web_existem_no_contrato():
    texto = (RAIZ / "contracts" / "openapi.yaml").read_text(encoding="utf-8")
    for tipo in ("servico-indisponivel", "versao-desatualizada", "transicao-invalida", "sem-permissao"):
        assert f"{PREFIXO}{tipo}" in texto


def test_texto_longo_para_audio():
    erro = ErroApi(422, type=f"{PREFIXO}texto-longo-para-audio", detail="Texto acima do limite.")
    assert erro.mensagem_amigavel == (
        "Esta resposta é longa demais para ouvir. Leia o texto ou use o leitor de tela."
    )


def test_transporte_real_do_httpx_esta_bloqueado_nos_testes():
    # RuntimeError (e não httpx.HTTPError) para o teste quebrar em vez de virar "sem conexão".
    with pytest.raises(RuntimeError, match="teste tentou acessar a rede"):
        ClienteHttp("http://127.0.0.1:9").listar_servicos()
