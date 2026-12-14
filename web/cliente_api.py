"""Único ponto de acesso da web à API (contrato `contracts/openapi.yaml` v1).

A web nunca fala com o banco nem com a OpenAI: tudo passa por aqui (docs/02 §2). Este módulo não
importa `seplag_ia` e não usa Streamlit; quem guarda tokens em `st.session_state` é
`componentes/sessao.py`, que passa os tokens para cá e recebe os novos pelos callbacks.

Dois modos, escolhidos pela variável de ambiente `MOCK`:

- `MOCK=1`: `ClienteMock` devolve dados FICTÍCIOS de `web/mock/*.json`, no formato dos schemas do
  contrato (os testes validam isso contra o openapi.yaml). Serve para trabalhar antes da API existir.
- Sem `MOCK`: `ClienteHttp` chama a API com `httpx` (dependência do pyproject), com timeout,
  `X-Correlation-ID` por requisição, uma tentativa de renovar o token no 401 (serializada por
  sessão, ver `ClienteHttp`) e erros RFC 7807 convertidos em `ErroApi`.

Variáveis de ambiente: `MOCK` ("1" liga o mock), `API_URL` (URL base da API, padrão
`http://localhost:8000`; fora de localhost/127.0.0.1 precisa ser `https`) e `AMBIENTE` (o mesmo
indicador de `seplag_ia.core.config`: `desenvolvimento`, `teste`, `preview` ou `producao`; com
`producao`, `MOCK=1` é recusado). Configuração inválida levanta `ConfiguracaoInvalida`.
Segurança: token e dado pessoal nunca vão para log; o log só tem método, caminho, status e
correlation_id.

Para crescer: acrescente o método no `ClienteApi` (Protocol), implemente nos dois clientes, ponha o
dado fictício em `web/mock/` e acrescente a validação contra o schema em
`tests/unit/web/test_web_cliente_api.py`.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import threading
import uuid
from collections.abc import Callable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, NotRequired, Protocol, TypedDict
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)
# O httpx registra a URL completa em INFO; fica em WARNING para o log da web seguir o nosso formato.
logging.getLogger("httpx").setLevel(logging.WARNING)

VARIAVEL_MOCK = "MOCK"
VARIAVEL_URL = "API_URL"
VARIAVEL_AMBIENTE = "AMBIENTE"  # mesmo nome e valores de `seplag_ia.core.config`
AMBIENTES_SEM_MOCK = frozenset({"producao"})
HOSTS_LOCAIS = frozenset({"localhost", "127.0.0.1"})
URL_PADRAO = "http://localhost:8000"
TIMEOUT_PADRAO = httpx.Timeout(10.0, connect=5.0)
PASTA_MOCK = Path(__file__).resolve().parent / "mock"

Perfil = Literal["solicitante", "atendente", "revisor", "gestor", "curador_acervo", "auditor", "admin"]
PERFIS: tuple[Perfil, ...] = (
    "solicitante",
    "atendente",
    "revisor",
    "gestor",
    "curador_acervo",
    "auditor",
    "admin",
)

_PREFIXO_PROBLEMA = "https://seplag-ia.exemplo.gov.br/problemas/"


# ------------------------------------------------------------------ tipos (schemas do contrato)
class AceitePendente(TypedDict):
    """Item de `UsuarioSessao.aceites_pendentes`."""

    tipo: Literal["termo_uso", "politica_privacidade"]
    versao_vigente: str


class UsuarioSessao(TypedDict):
    """Schema `UsuarioSessao` (resposta de `GET /v1/auth/eu`)."""

    id: str
    nome_exibicao: str
    papeis: list[str]
    permissoes: list[str]
    email_mascarado: NotRequired[str]
    aceites_pendentes: NotRequired[list[AceitePendente]]


class Tokens(TypedDict):
    """Schema `Tokens`. Guardado só em `st.session_state` (nunca na URL nem em log)."""

    access_token: str
    token_type: Literal["Bearer"]
    expires_in: int
    refresh_token: str
    refresh_expires_in: int


class CampoObrigatorio(TypedDict):
    """Item de `Servico.campos_obrigatorios`."""

    nome: str
    rotulo: str
    tipo: Literal["texto", "data", "numero", "opcao"]
    opcoes: NotRequired[list[str]]


class FonteDocumento(TypedDict):
    """Schema `FonteDocumento`: trecho do acervo que comprova um dado do catálogo."""

    documento_id: str
    trecho: str
    url: NotRequired[str]


class CanalOficial(TypedDict, total=False):
    """Item de `Servico.canais_oficiais` (a API só publica canal com `fonte`, 1.3.0)."""

    nome: str
    url: str
    fonte: FonteDocumento


class Servico(TypedDict):
    """Schema `Servico` (item de `GET /v1/servicos`)."""

    codigo: str
    nome: str
    tag: str
    tipo_atendimento: str
    aceita_solicitacao_formal: bool
    descricao: NotRequired[str]  # texto curto dos cartões (1.3.0), até 160 caracteres
    perguntas_exemplo: NotRequired[list[str]]  # vazia/ausente: a web não mostra sugestões
    campos_obrigatorios: NotRequired[list[CampoObrigatorio]]
    anexos_obrigatorios: NotRequired[list[str]]
    canais_oficiais: NotRequired[list[CanalOficial]]


class Notificacao(TypedDict):
    """Schema `Notificacao`."""

    id: str
    tipo: str
    titulo: str
    criada_em: str
    lida: bool
    texto: NotRequired[str]
    protocolo: NotRequired[str | None]
    relatorio_id: NotRequired[str | None]  # em `relatorio_pronto_revisao` (1.3.0)


class PaginaNotificacoes(TypedDict):
    """Resposta 200 de `GET /v1/notificacoes` (`Paginacao` + `nao_lidas`)."""

    itens: list[Notificacao]
    total: int
    pagina: int
    por_pagina: int
    nao_lidas: int


# ------------------------------------------------------------------ erro RFC 7807
_MENSAGENS_POR_TIPO = {
    "sem-permissao": "Você não tem acesso a esta área. Se precisar, fale com o administrador.",
    "aceite-pendente": "Há uma nova versão dos termos de uso. Leia e aceite para continuar.",
    "transicao-invalida": (
        "Este pedido mudou de situação enquanto você trabalhava. Os dados foram atualizados."
    ),
    # 409 de edição concorrente (1.3.0, L20); texto da fluxos §7.
    "versao-desatualizada": (
        "Alguém salvou uma versão nova enquanto você editava. Seu texto foi mantido aqui."
    ),
    "texto-longo-para-audio": (
        "Esta resposta é longa demais para ouvir. Leia o texto ou use o leitor de tela."
    ),
    "tipo-arquivo-nao-permitido": (
        "Este tipo de arquivo não é aceito. Use PDF, imagem (PNG/JPG), Word, Excel, CSV, JSON ou áudio."
    ),
}
_MENSAGENS_POR_STATUS = {
    401: "Sua sessão terminou. Entre de novo para continuar: o que você digitou nesta página foi guardado.",
    403: _MENSAGENS_POR_TIPO["sem-permissao"],
    404: "Não encontramos este item na sua conta.",
    413: "Este arquivo passa de 4 MB. Envie um arquivo menor ou divida em partes.",
}
# 403 segregacao-de-funcoes: a web mostra o `detail` da API; este texto só entra se ele vier vazio.
_MENSAGEM_SEGREGACAO = "Quem editou a última versão não pode aprová-la. Peça a outro revisor ou ao gestor."
_MENSAGEM_TECNICA = "Não conseguimos falar com o servidor agora. Tente de novo em instantes."
# 503 `servico-indisponivel`: dependência não configurada no ambiente (contrato, ServicoIndisponivel).
_MENSAGEM_INDISPONIVEL_AUTH = "Login temporariamente indisponível. Tente de novo mais tarde."
_MENSAGEM_INDISPONIVEL = "Este serviço está temporariamente indisponível. Tente de novo mais tarde."
_PREFIXO_AUTH = "/v1/auth/"


class ConfiguracaoInvalida(ValueError):
    """`API_URL` sem https fora do localhost, ou `MOCK=1` com `AMBIENTE=producao`."""


class ErroApi(Exception):
    """Erro da API no formato RFC 7807/9457 (schema `Problema`), ou falha de conexão.

    Atributos: `status` (0 = sem resposta: timeout ou sem conexão), `type`, `title`, `detail`,
    `correlation_id` (o da resposta ou, sem resposta, o que a web enviou), `erros` (422, por campo),
    `retry_after` (429, em segundos), `extras` (demais campos, ex.: `situacao_atual`) e `caminho`
    (rota chamada, para escolher o texto do 503 `servico-indisponivel`).
    """

    def __init__(
        self,
        status: int,
        type: str = "about:blank",  # nome do campo no RFC 7807
        title: str = "",
        detail: str = "",
        correlation_id: str | None = None,
        erros: list[dict[str, str]] | None = None,
        retry_after: int | None = None,
        extras: Mapping[str, Any] | None = None,
        caminho: str = "",
    ) -> None:
        self.status = status
        self.type = type
        self.title = title
        self.detail = detail
        self.correlation_id = correlation_id
        self.erros = list(erros or [])
        self.retry_after = retry_after
        self.extras = dict(extras or {})
        self.caminho = caminho
        super().__init__(f"{status} {title or type}".strip())

    @property
    def tipo_curto(self) -> str:
        """Último trecho do `type` (ex.: `sem-permissao`); vazio para `about:blank`."""
        return self.type.removeprefix(_PREFIXO_PROBLEMA) if self.type.startswith(_PREFIXO_PROBLEMA) else ""

    @property
    def tecnico(self) -> bool:
        """True para 5xx e falta de conexão: a tela mostra o código para suporte."""
        return self.status == 0 or self.status >= 500

    @property
    def codigo_suporte(self) -> str:
        """Os 8 primeiros caracteres do correlation_id, mostrados como "Código para suporte"."""
        return (self.correlation_id or "")[:8]

    @property
    def mensagem_amigavel(self) -> str:
        """Texto acionável para a pessoa (fluxos §7). Nunca mostra a permissão técnica."""
        if self.tipo_curto == "servico-indisponivel":  # antes de `tecnico`: é um 503
            if self.caminho.startswith(_PREFIXO_AUTH):
                return _MENSAGEM_INDISPONIVEL_AUTH
            return _MENSAGEM_INDISPONIVEL
        if self.tecnico:
            return _MENSAGEM_TECNICA
        if self.tipo_curto == "segregacao-de-funcoes":
            return self.detail or _MENSAGEM_SEGREGACAO
        if self.tipo_curto in _MENSAGENS_POR_TIPO:
            return _MENSAGENS_POR_TIPO[self.tipo_curto]
        if self.status == 429:
            espera = f" em {self.retry_after} segundos" if self.retry_after else " em instantes"
            return f"Muitas tentativas seguidas. Tente de novo{espera}."
        if self.status in _MENSAGENS_POR_STATUS:
            return _MENSAGENS_POR_STATUS[self.status]
        return self.detail or _MENSAGEM_TECNICA

    @classmethod
    def de_problema(
        cls,
        status: int,
        corpo: Mapping[str, Any] | None,
        correlation_id: str | None = None,
        retry_after: int | None = None,
        caminho: str = "",
    ) -> ErroApi:
        """Monta o erro a partir do corpo `problem+json` (ou sem corpo, como o 413 da Vercel)."""
        dados = dict(corpo or {})
        conhecidos = {"type", "title", "status", "detail", "correlation_id", "erros"}
        return cls(
            status=int(dados.get("status") or status),
            type=str(dados.get("type") or "about:blank"),
            title=str(dados.get("title") or ""),
            detail=str(dados.get("detail") or ""),
            correlation_id=str(dados.get("correlation_id") or correlation_id or "") or None,
            erros=[e for e in dados.get("erros") or [] if isinstance(e, dict)],
            retry_after=retry_after,
            extras={k: v for k, v in dados.items() if k not in conhecidos},
            caminho=caminho,
        )

    @classmethod
    def de_resposta(cls, resposta: httpx.Response, correlation_id_enviado: str | None = None) -> ErroApi:
        """Converte uma resposta HTTP de erro. Corpo que não é JSON vira só status + correlation_id."""
        try:
            corpo = resposta.json()
        except ValueError:
            corpo = None
        if not isinstance(corpo, dict):
            corpo = None
        retry = resposta.headers.get("Retry-After")
        return cls.de_problema(
            resposta.status_code,
            corpo,
            correlation_id=resposta.headers.get("X-Correlation-ID") or correlation_id_enviado,
            retry_after=int(retry) if retry and retry.isdigit() else None,
            caminho=resposta.request.url.path,
        )


# ------------------------------------------------------------------ interface comum
class ClienteApi(Protocol):
    """Operações que a web usa. Nomes seguem o `operationId` do contrato."""

    def auth_eu(self) -> UsuarioSessao:
        """`GET /v1/auth/eu` (`conta:propria`): dados, papéis e permissões da sessão."""
        ...

    def sair(self) -> None:
        """`POST /v1/auth/logout` (`conta:propria`): encerra a sessão atual."""
        ...

    def listar_servicos(self) -> list[Servico]:
        """`GET /v1/servicos` (`publico`): catálogo de serviços ativos."""
        ...

    def listar_notificacoes(
        self, nao_lidas: bool = False, pagina: int = 1, por_pagina: int = 20
    ) -> PaginaNotificacoes:
        """`GET /v1/notificacoes` (`conta:propria`)."""
        ...

    def contar_notificacoes_nao_lidas(self) -> int:
        """Número do sino: campo `nao_lidas` de `GET /v1/notificacoes?nao_lidas=true&por_pagina=1`."""
        ...


ObterTokens = Callable[[], Tokens | None]
GuardarTokens = Callable[[Tokens | None], None]
AoRegistrarCorrelacao = Callable[[str], None]

# Respostas do refresh que encerram a sessão (refresh inválido, expirado, reusado ou corpo recusado).
# Qualquer outra (429, 503 `servico-indisponivel`, 5xx, sem conexão) é passageira: os tokens ficam.
STATUS_REFRESH_DEFINITIVO = frozenset({400, 401, 422})
_CHAVES_TOKENS = frozenset(Tokens.__annotations__)


def _tokens_validos(dados: Any) -> bool:
    """True se `dados` tem todas as chaves do schema `Tokens`, com os tokens em texto não vazio."""
    return (
        isinstance(dados, dict)
        and _CHAVES_TOKENS.issubset(dados)
        and all(isinstance(dados[c], str) and dados[c] for c in ("access_token", "refresh_token"))
    )


# ------------------------------------------------------------------ cliente HTTP real
class ClienteHttp:
    """Cliente da API real com `httpx`.

    O cliente NÃO guarda cópia dos tokens: `obter_tokens()` lê o `st.session_state` a cada chamada
    e `guardar_tokens(novos | None)` grava lá. Assim, vários clientes da mesma sessão enxergam
    sempre o par de tokens mais recente.

    Em 401, renova uma vez com `POST /v1/auth/refresh`, dentro de `trava` (um `threading.Lock` POR
    SESSÃO, dado por `componentes/sessao.py`). O refresh token é de uso único e a API revoga a
    sessão inteira se ele for reusado (RNF-SEG-04), então:

    - já dentro da trava, se o refresh guardado não é mais o que esta chamada usou, outro cliente
      já renovou: usa os tokens novos e repete a chamada, sem novo POST de refresh;
    - 200 com todas as chaves de `Tokens`: guarda e repete a chamada;
    - 400, 401, 422 ou 200 sem as chaves de `Tokens`: encerra a sessão (`guardar_tokens(None)`) e
      levanta o 401 original;
    - 429, 503, outros 5xx e falta de conexão: levanta o `ErroApi` do refresh e MANTÉM os tokens.

    `ao_registrar_correlacao` recebe o correlation_id de cada chamada, para a tela mostrar o
    "código para suporte". `transporte` serve aos testes (`httpx.MockTransport`).
    """

    def __init__(
        self,
        url_base: str = URL_PADRAO,
        obter_tokens: ObterTokens | None = None,
        *,
        guardar_tokens: GuardarTokens | None = None,
        trava: threading.Lock | None = None,
        ao_registrar_correlacao: AoRegistrarCorrelacao | None = None,
        timeout: httpx.Timeout = TIMEOUT_PADRAO,
        transporte: httpx.BaseTransport | None = None,
    ) -> None:
        self._url_base = url_base.rstrip("/")
        self._obter_tokens: ObterTokens = obter_tokens or (lambda: None)
        self._guardar_tokens = guardar_tokens
        self._trava = trava or threading.Lock()
        self._ao_registrar_correlacao = ao_registrar_correlacao
        self._timeout = timeout
        self._transporte = transporte

    # -- infraestrutura
    def _enviar(
        self,
        metodo: str,
        caminho: str,
        *,
        params: Mapping[str, Any] | None,
        corpo: Any,
        tokens: Tokens | None,
    ) -> tuple[httpx.Response, str]:
        correlation_id = str(uuid.uuid4())
        cabecalhos = {"X-Correlation-ID": correlation_id, "Accept": "application/json"}
        if tokens:
            cabecalhos["Authorization"] = f"Bearer {tokens['access_token']}"
        try:
            with httpx.Client(
                base_url=self._url_base, timeout=self._timeout, transport=self._transporte
            ) as http:
                resposta = http.request(metodo, caminho, params=params, json=corpo, headers=cabecalhos)
        except httpx.HTTPError as erro:
            logger.warning(
                "api_sem_resposta",
                extra={"metodo": metodo, "caminho": caminho, "correlation_id": correlation_id},
            )
            self._registrar(correlation_id)
            raise ErroApi(
                0, title="Sem conexão com o servidor", correlation_id=correlation_id, caminho=caminho
            ) from erro
        recebido = resposta.headers.get("X-Correlation-ID") or correlation_id
        self._registrar(recebido)
        logger.info(
            "api_chamada",
            extra={
                "metodo": metodo,
                "caminho": caminho,
                "status": resposta.status_code,
                "correlation_id": recebido,
            },
        )
        return resposta, correlation_id

    def _registrar(self, correlation_id: str) -> None:
        if self._ao_registrar_correlacao:
            self._ao_registrar_correlacao(correlation_id)

    def _encerrar_sessao(self) -> None:
        if self._guardar_tokens:
            self._guardar_tokens(None)

    def _renovar(self, usados: Tokens) -> bool:
        """Renova os tokens (serializado). True = há tokens novos para repetir a chamada.

        False = sessão encerrada. Falha passageira levanta `ErroApi` e mantém os tokens.
        """
        with self._trava:
            atuais = self._obter_tokens()
            if not atuais:
                return False
            if atuais["refresh_token"] != usados["refresh_token"]:
                return True  # outro cliente da sessão já renovou
            resposta, enviado = self._enviar(
                "POST",
                "/v1/auth/refresh",
                params=None,
                corpo={"refresh_token": atuais["refresh_token"]},
                tokens=None,
            )
            if resposta.status_code == 200:
                try:
                    novos = resposta.json()
                except ValueError:
                    novos = None
                if _tokens_validos(novos):
                    if self._guardar_tokens:
                        self._guardar_tokens(novos)
                    return True
                logger.warning("api_refresh_resposta_invalida", extra={"correlation_id": enviado})
                self._encerrar_sessao()
                return False
            if resposta.status_code in STATUS_REFRESH_DEFINITIVO:
                self._encerrar_sessao()
                return False
            raise ErroApi.de_resposta(resposta, enviado)

    def _requisitar(
        self,
        metodo: str,
        caminho: str,
        *,
        params: Mapping[str, Any] | None = None,
        corpo: Any = None,
        autenticado: bool = True,
    ) -> Any:
        """Faz a chamada e devolve o JSON (ou None em 204). Erro HTTP vira `ErroApi`."""
        tokens = self._obter_tokens() if autenticado else None
        resposta, enviado = self._enviar(metodo, caminho, params=params, corpo=corpo, tokens=tokens)
        if resposta.status_code == 401 and tokens and self._renovar(tokens):
            resposta, enviado = self._enviar(
                metodo, caminho, params=params, corpo=corpo, tokens=self._obter_tokens()
            )
        if resposta.status_code >= 400:
            raise ErroApi.de_resposta(resposta, enviado)
        if resposta.status_code == 204 or not resposta.content:
            return None
        return resposta.json()

    # -- operações
    def auth_eu(self) -> UsuarioSessao:
        """`GET /v1/auth/eu`."""
        return self._requisitar("GET", "/v1/auth/eu")

    def sair(self) -> None:
        """`POST /v1/auth/logout`. A web descarta os tokens mesmo se a chamada falhar."""
        self._requisitar("POST", "/v1/auth/logout")

    def listar_servicos(self) -> list[Servico]:
        """`GET /v1/servicos` (público, sem token)."""
        return self._requisitar("GET", "/v1/servicos", autenticado=False)

    def listar_notificacoes(
        self, nao_lidas: bool = False, pagina: int = 1, por_pagina: int = 20
    ) -> PaginaNotificacoes:
        """`GET /v1/notificacoes`."""
        params = {"nao_lidas": str(nao_lidas).lower(), "pagina": pagina, "por_pagina": por_pagina}
        return self._requisitar("GET", "/v1/notificacoes", params=params)

    def contar_notificacoes_nao_lidas(self) -> int:
        """Número do sino."""
        return int(self.listar_notificacoes(nao_lidas=True, por_pagina=1)["nao_lidas"])


# ------------------------------------------------------------------ cliente MOCK
@lru_cache(maxsize=8)
def _ler_mock(nome: str) -> Any:
    return json.loads((PASTA_MOCK / nome).read_text(encoding="utf-8"))


def _mock(nome: str) -> Any:
    """Cópia dos dados fictícios (quem chama pode alterar sem estragar o original)."""
    return copy.deepcopy(_ler_mock(nome))


_PREFIXO_TOKEN_MOCK = "mock-acesso-"  # noqa: S105 - prefixo do token FICTÍCIO do MOCK


class ClienteMock:
    """Cliente com dados FICTÍCIOS (`MOCK=1`), no formato dos schemas do contrato.

    O perfil da sessão fica no próprio token fictício (`mock-acesso-<perfil>`), criado por
    `entrar_como`, o login de teste que só existe neste modo.
    """

    def __init__(
        self,
        tokens: Tokens | None = None,
        *,
        ao_registrar_correlacao: AoRegistrarCorrelacao | None = None,
    ) -> None:
        self._tokens = tokens
        self._ao_registrar_correlacao = ao_registrar_correlacao

    def _registrar(self) -> str:
        correlation_id = str(uuid.uuid4())
        if self._ao_registrar_correlacao:
            self._ao_registrar_correlacao(correlation_id)
        return correlation_id

    def _perfil(self) -> Perfil:
        correlation_id = self._registrar()
        token = (self._tokens or {}).get("access_token", "")
        perfil = token.removeprefix(_PREFIXO_TOKEN_MOCK)
        if not token.startswith(_PREFIXO_TOKEN_MOCK) or perfil not in PERFIS:
            raise ErroApi(
                401,
                type=f"{_PREFIXO_PROBLEMA}nao-autenticado",
                title="Não autenticado",
                detail="Sessão expirada. Entre novamente.",
                correlation_id=correlation_id,
            )
        return perfil  # type: ignore[return-value]

    @staticmethod
    def entrar_como(perfil: str) -> Tokens:
        """Login de TESTE (só no MOCK): devolve tokens fictícios do perfil. `ValueError` se não existir."""
        if perfil not in PERFIS:
            raise ValueError(f"Perfil desconhecido: {perfil!r}")
        return {
            "access_token": f"{_PREFIXO_TOKEN_MOCK}{perfil}",
            "token_type": "Bearer",
            "expires_in": 900,
            "refresh_token": f"mock-refresh-{perfil}-{'0' * 32}",
            "refresh_expires_in": 604800,
        }

    def auth_eu(self) -> UsuarioSessao:
        """Usuário fictício do perfil do token (`web/mock/usuarios.json`)."""
        return _mock("usuarios.json")[self._perfil()]

    def sair(self) -> None:
        """Nada a revogar no mock."""
        self._registrar()

    def listar_servicos(self) -> list[Servico]:
        """Catálogo SEP01–SEP10 + GERAL (cópia dos rótulos do PR #83 em `web/mock/servicos.json`)."""
        self._registrar()
        return _mock("servicos.json")

    def listar_notificacoes(
        self, nao_lidas: bool = False, pagina: int = 1, por_pagina: int = 20
    ) -> PaginaNotificacoes:
        """Notificações fictícias: as de solicitante para todos e as de equipe para quem tem `fila:ver`."""
        perfil = self._perfil()
        dados = _mock("notificacoes.json")
        todas: list[Notificacao] = dados["solicitante"]
        if "fila:ver" in _mock("usuarios.json")[perfil]["permissoes"]:
            todas = todas + dados["equipe"]
        todas.sort(key=lambda n: n["criada_em"], reverse=True)
        filtradas = [n for n in todas if not n["lida"]] if nao_lidas else todas
        inicio = (pagina - 1) * por_pagina
        return {
            "itens": filtradas[inicio : inicio + por_pagina],
            "total": len(filtradas),
            "pagina": pagina,
            "por_pagina": por_pagina,
            "nao_lidas": sum(1 for n in todas if not n["lida"]),
        }

    def contar_notificacoes_nao_lidas(self) -> int:
        """Número do sino."""
        return self.listar_notificacoes(nao_lidas=True, por_pagina=1)["nao_lidas"]


# ------------------------------------------------------------------ fábrica
def modo_mock(ambiente: Mapping[str, str] | None = None) -> bool:
    """True quando `MOCK=1` (lido a cada chamada, para os testes poderem ligar e desligar).

    Levanta `ConfiguracaoInvalida` se `MOCK=1` vier com `AMBIENTE=producao`: o login de teste e os
    dados fictícios nunca podem ir ao ar.
    """
    env = os.environ if ambiente is None else ambiente
    ligado = env.get(VARIAVEL_MOCK, "").strip() == "1"
    if ligado and env.get(VARIAVEL_AMBIENTE, "").strip().lower() in AMBIENTES_SEM_MOCK:
        raise ConfiguracaoInvalida("MOCK=1 não é permitido com AMBIENTE=producao.")
    return ligado


def url_da_api(ambiente: Mapping[str, str] | None = None) -> str:
    """`API_URL` (ou o padrão local). Exige `https` fora de localhost/127.0.0.1."""
    env = os.environ if ambiente is None else ambiente
    url = env.get(VARIAVEL_URL, "").strip() or URL_PADRAO
    partes = urlsplit(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ConfiguracaoInvalida("API_URL precisa ser uma URL http(s) completa.")
    if partes.scheme != "https" and partes.hostname not in HOSTS_LOCAIS:
        raise ConfiguracaoInvalida("API_URL precisa usar https fora de localhost/127.0.0.1.")
    return url


def criar_cliente(
    obter_tokens: ObterTokens | None = None,
    *,
    guardar_tokens: GuardarTokens | None = None,
    trava: threading.Lock | None = None,
    ao_registrar_correlacao: AoRegistrarCorrelacao | None = None,
    ambiente: Mapping[str, str] | None = None,
) -> ClienteMock | ClienteHttp:
    """Cliente certo para o ambiente: `ClienteMock` com `MOCK=1`, senão `ClienteHttp` em `API_URL`.

    `obter_tokens` lê os tokens da sessão a cada chamada; `trava` é a trava de refresh da sessão.
    """
    env = os.environ if ambiente is None else ambiente
    obter = obter_tokens or (lambda: None)
    if modo_mock(env):
        return ClienteMock(obter(), ao_registrar_correlacao=ao_registrar_correlacao)
    return ClienteHttp(
        url_da_api(env),
        obter,
        guardar_tokens=guardar_tokens,
        trava=trava,
        ao_registrar_correlacao=ao_registrar_correlacao,
    )
