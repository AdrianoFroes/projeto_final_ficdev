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
import hashlib
import json
import logging
import os
import re
import threading
import uuid
from collections.abc import Callable, Mapping, MutableMapping
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, ClassVar, Literal, NotRequired, Protocol, TypedDict
from urllib.parse import urlsplit

import httpx
from componentes.cpf import cpf_valido, normalizar_cpf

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


class DesafioCodigo(TypedDict):
    """Schema `DesafioCodigo` (cadastro, reenvio, recuperação) e `Desafio2fa` (com `email_mascarado`)."""

    desafio_id: str
    expira_em: str
    reenvio_disponivel_em: str
    email_mascarado: NotRequired[str]


class LoginResposta(TypedDict):
    """Schema `LoginResposta`: `etapa="2fa"` traz `desafio`; `etapa="concluido"` traz `tokens`."""

    etapa: Literal["2fa", "concluido"]
    desafio: NotRequired[DesafioCodigo]
    tokens: NotRequired[Tokens]


class AceiteTermos(TypedDict):
    """Schema `AceiteTermos`: versões aceitas do termo de uso e da política de privacidade."""

    termo_uso_versao: str
    politica_privacidade_versao: str


class TermoVigente(TypedDict):
    """Schema `TermoVigente` (item de `GET /v1/termos/vigentes`): traz `url` ou `texto_markdown`."""

    tipo: Literal["termo_uso", "politica_privacidade"]
    versao: str
    vigente_desde: str
    url: NotRequired[str]
    texto_markdown: NotRequired[str]


class Consentimento(TypedDict):
    """Schema `Consentimento`."""

    id: str
    tipo: Literal["termo_uso", "politica_privacidade"]
    versao: str
    aceito_em: str
    revogado_em: NotRequired[str | None]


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

    def catalogo_termos_vigentes(self) -> list[TermoVigente]:
        """`GET /v1/termos/vigentes` (`publico`): versão e texto/endereço dos dois documentos LGPD."""
        ...

    def listar_notificacoes(
        self, nao_lidas: bool = False, pagina: int = 1, por_pagina: int = 20
    ) -> PaginaNotificacoes:
        """`GET /v1/notificacoes` (`conta:propria`)."""
        ...

    def contar_notificacoes_nao_lidas(self) -> int:
        """Número do sino: campo `nao_lidas` de `GET /v1/notificacoes?nao_lidas=true&por_pagina=1`."""
        ...

    # -- entrada (S02–S07). Rotas públicas: sem token e sem renovação no 401.
    def auth_cadastrar(
        self, nome: str, cpf: str, email: str, senha: str, aceite_termos: AceiteTermos
    ) -> DesafioCodigo:
        """`POST /v1/auth/cadastro` (`publico`): 202 sempre, exista ou não a conta (sem enumeração)."""
        ...

    def auth_confirmar_email(self, desafio_id: str, codigo: str) -> None:
        """`POST /v1/auth/confirmar-email` (`publico`): 204 ativa a conta; 401 código errado ou vencido."""
        ...

    def auth_reenviar_codigo(self, desafio_id: str) -> DesafioCodigo:
        """`POST /v1/auth/codigo/reenvio` (`publico`): 202 sempre; 429 antes de 60 s."""
        ...

    def auth_login(self, login: str, senha: str) -> LoginResposta:
        """`POST /v1/auth/login` (`publico`): etapa 2fa ou concluido; 401 genérico; 429 bloqueio."""
        ...

    def auth_verificar_2fa(self, desafio_id: str, codigo: str) -> Tokens:
        """`POST /v1/auth/2fa` (`publico`): tokens da sessão; 401 código errado."""
        ...

    def auth_iniciar_recuperacao_senha(self, login: str) -> DesafioCodigo:
        """`POST /v1/auth/senha/recuperacao` (`publico`): 202 sempre (sem enumeração)."""
        ...

    def auth_redefinir_senha(self, desafio_id: str, codigo: str, nova_senha: str) -> None:
        """`POST /v1/auth/senha/redefinicao` (`publico`): 204 e todas as sessões encerradas."""
        ...

    def titular_listar_consentimentos(self) -> list[Consentimento]:
        """`GET /v1/meus-dados/consentimentos` (`conta:propria`)."""
        ...

    def titular_aceitar_termos(self, aceite: AceiteTermos) -> list[Consentimento]:
        """`POST /v1/meus-dados/consentimentos` (`conta:propria`): 201; 409 se a versão não é a vigente."""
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

    def catalogo_termos_vigentes(self) -> list[TermoVigente]:
        """`GET /v1/termos/vigentes` (público, sem token)."""
        return self._requisitar("GET", "/v1/termos/vigentes", autenticado=False)

    def listar_notificacoes(
        self, nao_lidas: bool = False, pagina: int = 1, por_pagina: int = 20
    ) -> PaginaNotificacoes:
        """`GET /v1/notificacoes`."""
        params = {"nao_lidas": str(nao_lidas).lower(), "pagina": pagina, "por_pagina": por_pagina}
        return self._requisitar("GET", "/v1/notificacoes", params=params)

    def contar_notificacoes_nao_lidas(self) -> int:
        """Número do sino."""
        return int(self.listar_notificacoes(nao_lidas=True, por_pagina=1)["nao_lidas"])

    # -- entrada (rotas públicas: `autenticado=False`, então um 401 não tenta renovar token)
    def _publica(self, caminho: str, corpo: Mapping[str, Any]) -> Any:
        return self._requisitar("POST", caminho, corpo=dict(corpo), autenticado=False)

    def auth_cadastrar(
        self, nome: str, cpf: str, email: str, senha: str, aceite_termos: AceiteTermos
    ) -> DesafioCodigo:
        """`POST /v1/auth/cadastro`."""
        corpo = {"nome": nome, "cpf": cpf, "email": email, "senha": senha, "aceite_termos": aceite_termos}
        return self._publica("/v1/auth/cadastro", corpo)

    def auth_confirmar_email(self, desafio_id: str, codigo: str) -> None:
        """`POST /v1/auth/confirmar-email`."""
        self._publica("/v1/auth/confirmar-email", {"desafio_id": desafio_id, "codigo": codigo})

    def auth_reenviar_codigo(self, desafio_id: str) -> DesafioCodigo:
        """`POST /v1/auth/codigo/reenvio`."""
        return self._publica("/v1/auth/codigo/reenvio", {"desafio_id": desafio_id})

    def auth_login(self, login: str, senha: str) -> LoginResposta:
        """`POST /v1/auth/login`."""
        return self._publica("/v1/auth/login", {"login": login, "senha": senha})

    def auth_verificar_2fa(self, desafio_id: str, codigo: str) -> Tokens:
        """`POST /v1/auth/2fa`."""
        return self._publica("/v1/auth/2fa", {"desafio_id": desafio_id, "codigo": codigo})

    def auth_iniciar_recuperacao_senha(self, login: str) -> DesafioCodigo:
        """`POST /v1/auth/senha/recuperacao`."""
        return self._publica("/v1/auth/senha/recuperacao", {"login": login})

    def auth_redefinir_senha(self, desafio_id: str, codigo: str, nova_senha: str) -> None:
        """`POST /v1/auth/senha/redefinicao`."""
        corpo = {"desafio_id": desafio_id, "codigo": codigo, "nova_senha": nova_senha}
        self._publica("/v1/auth/senha/redefinicao", corpo)

    def titular_listar_consentimentos(self) -> list[Consentimento]:
        """`GET /v1/meus-dados/consentimentos`."""
        return self._requisitar("GET", "/v1/meus-dados/consentimentos")

    def titular_aceitar_termos(self, aceite: AceiteTermos) -> list[Consentimento]:
        """`POST /v1/meus-dados/consentimentos`."""
        return self._requisitar("POST", "/v1/meus-dados/consentimentos", corpo=dict(aceite))


# ------------------------------------------------------------------ cliente MOCK
@lru_cache(maxsize=8)
def _ler_mock(nome: str) -> Any:
    return json.loads((PASTA_MOCK / nome).read_text(encoding="utf-8"))


def _mock(nome: str) -> Any:
    """Cópia dos dados fictícios (quem chama pode alterar sem estragar o original)."""
    return copy.deepcopy(_ler_mock(nome))


_PREFIXO_TOKEN_MOCK = "mock-acesso-"  # noqa: S105 - prefixo do token FICTÍCIO do MOCK
_TIPO_NAO_AUTENTICADO = f"{_PREFIXO_PROBLEMA}nao-autenticado"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

EstadoMock = MutableMapping[str, Any]


def _agora() -> datetime:
    """Relógio do MOCK (função própria para os testes poderem trocar)."""
    return datetime.now(UTC)


def _iso(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resumo(texto: str) -> str:
    """Resumo SHA-256 sem sal: só evita CPF, e-mail e senha em texto no estado do MOCK.

    NÃO é anonimização nem pseudonimização forte (LGPD): CPF e e-mail têm poucas combinações e o
    resumo sem sal se desfaz por força bruta. Serve aqui porque o MOCK só recebe dados FICTÍCIOS;
    a API real usa HMAC com chave (`cpf_hmac`) e scrypt na senha.
    """
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _mascarar_email(email: str) -> str:
    usuario, _, dominio = email.partition("@")
    return f"{usuario[:1]}***@{dominio}"


class ClienteMock:
    """Cliente com dados FICTÍCIOS (`MOCK=1`), no formato dos schemas do contrato.

    O perfil da sessão fica no próprio token fictício (`mock-acesso-<perfil>`, ou
    `mock-acesso-<perfil>.<sessão>` quando a sessão veio do login com código), criado por
    `entrar_como` (atalho de teste que só existe neste modo) ou por `auth_verificar_2fa`.

    **Entrada simulada (S02–S07).** Tudo FICTÍCIO e só deste modo:

    - contas em `CONTAS_FICTICIAS`, todas com a senha `SENHA_FICTICIA`; a de
      `termos.pendentes@exemplo.gov.br` entra com aceite de termos pendente (S07);
    - o código de verificação de qualquer desafio é `CODIGO_FICTICIO` (não existe e-mail no MOCK);
    - cadastro com CPF ou e-mail já usado responde o mesmo 202 (o contrato não deixa revelar que a
      conta existe), mas o código desse desafio nunca confere;
    - conta cadastrada e ainda não confirmada não entra (401 genérico, como uma senha errada);
    - código errado → 401; depois de `TENTATIVAS_CODIGO` erros o desafio deixa de valer;
    - reenvio antes de `ESPERA_REENVIO_S` → 429 com `Retry-After`;
    - `TENTATIVAS_LOGIN` senhas erradas seguidas → 429 por `BLOQUEIO_LOGIN_S`;
    - senha da lista `SENHAS_COMUNS` → 422 no campo da senha (o cliente não tem a lista).

    O que muda entre chamadas (contas novas, desafios, tentativas, sessões) fica em `estado`, um
    dicionário que a web guarda em `st.session_state` (ver `componentes/sessao.py`). Sem `estado`,
    cada instância começa do zero.
    """

    CODIGO_FICTICIO = "123456"
    SENHA_FICTICIA = "Ficticia#Teste2026"  # FICTÍCIA: senha das contas do MOCK
    CONTAS_FICTICIAS: tuple[dict[str, Any], ...] = (
        {
            "email": "maria.ficticia@exemplo.gov.br",
            "cpf": "35623012353",  # exemplo fictício do contrato (schema Cpf)
            "perfil": "solicitante",
            "nome_exibicao": "Maria",
            "aceite_pendente": False,
        },
        {
            "email": "termos.pendentes@exemplo.gov.br",
            "cpf": "64483778757",  # gerado ao acaso com dígitos verificadores válidos
            "perfil": "solicitante",
            "nome_exibicao": "Tereza",
            "aceite_pendente": True,
        },
    )
    VERSOES_VIGENTES: ClassVar[dict[str, str]] = {"termo_uso": "1.1", "politica_privacidade": "1.1"}
    SENHAS_COMUNS = frozenset({"senha@1234567", "password@1234", "123456789@abc", "mudar@123456"})
    TENTATIVAS_CODIGO = 5
    TENTATIVAS_LOGIN = 5
    ESPERA_REENVIO_S = 60
    VALIDADE_CODIGO_S = 600
    BLOQUEIO_LOGIN_S = 60

    def __init__(
        self,
        tokens: Tokens | None = None,
        *,
        ao_registrar_correlacao: AoRegistrarCorrelacao | None = None,
        estado: EstadoMock | None = None,
    ) -> None:
        self._tokens = tokens
        self._ao_registrar_correlacao = ao_registrar_correlacao
        self._estado: EstadoMock = {} if estado is None else estado

    def _registrar(self) -> str:
        correlation_id = str(uuid.uuid4())
        if self._ao_registrar_correlacao:
            self._ao_registrar_correlacao(correlation_id)
        return correlation_id

    def _erro(
        self,
        status: int,
        tipo: str,
        title: str,
        detail: str,
        erros: list[dict[str, str]] | None = None,
        retry_after: int | None = None,
    ) -> ErroApi:
        return ErroApi(
            status,
            type=f"{_PREFIXO_PROBLEMA}{tipo}",
            title=title,
            detail=detail,
            correlation_id=self._registrar(),
            erros=erros,
            retry_after=retry_after,
        )

    def _token(self) -> str:
        return (self._tokens or {}).get("access_token", "")

    def _perfil(self) -> Perfil:
        token = self._token()
        perfil = token.removeprefix(_PREFIXO_TOKEN_MOCK).split(".", 1)[0]
        if not token.startswith(_PREFIXO_TOKEN_MOCK) or perfil not in PERFIS:
            raise self._erro(401, "nao-autenticado", "Não autenticado", "Sessão expirada. Entre novamente.")
        self._registrar()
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

    # -- estado simulado
    def _contas(self) -> dict[str, dict[str, Any]]:
        if "contas" not in self._estado:
            self._estado["contas"] = {
                _resumo(c["email"]): {
                    "cpf": _resumo(c["cpf"]),
                    "senha": _resumo(self.SENHA_FICTICIA),
                    "ativa": True,
                    "perfil": c["perfil"],
                    "nome_exibicao": c["nome_exibicao"],
                    "email_mascarado": _mascarar_email(c["email"]),
                    "aceite_pendente": c["aceite_pendente"],
                }
                for c in self.CONTAS_FICTICIAS
            }
        return self._estado["contas"]

    def _secao(self, nome: str) -> dict[str, Any]:
        return self._estado.setdefault(nome, {})

    def _chave_login(self, login: str) -> str:
        cpf = normalizar_cpf(login)
        return f"cpf:{_resumo(cpf)}" if cpf else f"email:{_resumo(login.strip().casefold())}"

    def _achar_conta(self, login: str) -> str | None:
        cpf = normalizar_cpf(login)
        if cpf:
            alvo = _resumo(cpf)
            return next((chave for chave, c in self._contas().items() if c["cpf"] == alvo), None)
        chave = _resumo(login.strip().casefold())
        return chave if chave in self._contas() else None

    def _desafio(self, tipo: str, conta: str | None) -> DesafioCodigo:
        agora = _agora()
        desafio_id = str(uuid.uuid4())
        self._secao("desafios")[desafio_id] = {
            "tipo": tipo,
            "conta": conta,
            "tentativas": 0,
            "usado": False,
            "expira_em": _iso(agora + timedelta(seconds=self.VALIDADE_CODIGO_S)),
            "reenvio_em": _iso(agora + timedelta(seconds=self.ESPERA_REENVIO_S)),
        }
        return self._resposta_desafio(desafio_id)

    def _resposta_desafio(self, desafio_id: str) -> DesafioCodigo:
        dados = self._secao("desafios")[desafio_id]
        return {
            "desafio_id": desafio_id,
            "expira_em": dados["expira_em"],
            "reenvio_disponivel_em": dados["reenvio_em"],
        }

    def _validar_codigo(self, codigo: str) -> None:
        if not re.fullmatch(r"[0-9]{6}", codigo or ""):
            erros = [{"campo": "codigo", "mensagem": "O código tem 6 números."}]
            raise self._erro(422, "validacao", "Dados inválidos", "Confira os campos destacados.", erros)

    def _conferir_codigo(self, desafio_id: str, codigo: str, tipo: str) -> dict[str, Any]:
        self._validar_codigo(codigo)
        dados = self._secao("desafios").get(desafio_id)
        valido = (
            dados is not None
            and dados["tipo"] == tipo
            and dados["conta"] is not None
            and not dados["usado"]
            and dados["tentativas"] < self.TENTATIVAS_CODIGO
            and _agora() <= datetime.fromisoformat(dados["expira_em"].replace("Z", "+00:00"))
        )
        if valido and codigo == self.CODIGO_FICTICIO:
            dados["usado"] = True
            self._registrar()
            return dados
        if dados is not None:
            dados["tentativas"] += 1
        raise self._erro(401, "nao-autenticado", "Não autenticado", "Código incorreto ou vencido.")

    def _erros_senha(self, senha: str, campo: str) -> list[dict[str, str]]:
        if not 12 <= len(senha) <= 128:
            return [{"campo": campo, "mensagem": "A senha precisa ter de 12 a 128 caracteres."}]
        if senha.casefold() in self.SENHAS_COMUNS:
            return [{"campo": campo, "mensagem": "Esta senha é muito comum. Escolha outra."}]
        return []

    def _recusar_422(self, erros: list[dict[str, str]]) -> None:
        if erros:
            raise self._erro(422, "validacao", "Dados inválidos", "Confira os campos destacados.", erros)

    # -- operações
    def auth_eu(self) -> UsuarioSessao:
        """Usuário fictício do perfil do token (`web/mock/usuarios.json`), com o nome da conta e,
        se a conta tem aceite pendente, as versões vigentes em `aceites_pendentes`."""
        dados: UsuarioSessao = _mock("usuarios.json")[self._perfil()]
        sessao = self._secao("sessoes").get(self._token())
        if sessao:
            dados["nome_exibicao"] = sessao["nome_exibicao"]
            dados["email_mascarado"] = sessao["email_mascarado"]
            if sessao["aceite_pendente"]:
                dados["aceites_pendentes"] = [
                    {"tipo": tipo, "versao_vigente": versao}  # type: ignore[typeddict-item]
                    for tipo, versao in self.VERSOES_VIGENTES.items()
                ]
        return dados

    def sair(self) -> None:
        """Esquece a sessão simulada (o atalho `entrar_como` não tem o que revogar)."""
        self._secao("sessoes").pop(self._token(), None)
        self._registrar()

    def listar_servicos(self) -> list[Servico]:
        """Catálogo SEP01–SEP10 + GERAL (cópia dos rótulos do PR #83 em `web/mock/servicos.json`)."""
        self._registrar()
        return _mock("servicos.json")

    def catalogo_termos_vigentes(self) -> list[TermoVigente]:
        """Termos FICTÍCIOS de `web/mock/termos_vigentes.json` (versões = `VERSOES_VIGENTES`)."""
        self._registrar()
        return _mock("termos_vigentes.json")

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

    def auth_cadastrar(
        self, nome: str, cpf: str, email: str, senha: str, aceite_termos: AceiteTermos
    ) -> DesafioCodigo:
        """Valida como a API (422 por campo, inclusive versão dos termos diferente da vigente) e
        responde 202 mesmo se o CPF ou o e-mail já existem."""
        erros: list[dict[str, str]] = []
        if len(nome.strip()) < 3:
            erros.append({"campo": "nome", "mensagem": "Escreva o nome completo."})
        if not cpf_valido(cpf):
            erros.append({"campo": "cpf", "mensagem": "Este CPF não é válido. Confira os números."})
        if not _EMAIL.match(email.strip()):
            erros.append({"campo": "email", "mensagem": "Confira o e-mail."})
        erros += self._erros_senha(senha, "senha")
        enviadas = {
            "termo_uso": aceite_termos.get("termo_uso_versao"),
            "politica_privacidade": aceite_termos.get("politica_privacidade_versao"),
        }
        if enviadas != self.VERSOES_VIGENTES:
            erros.append({"campo": "aceite_termos", "mensagem": "Aceite as versões vigentes dos termos."})
        self._recusar_422(erros)
        email_normal = email.strip().casefold()
        if self._achar_conta(cpf) or self._achar_conta(email_normal):
            return self._desafio("cadastro", None)  # sem enumeração: o código nunca vai conferir
        chave = _resumo(email_normal)
        self._contas()[chave] = {
            "cpf": _resumo(normalizar_cpf(cpf) or ""),
            "senha": _resumo(senha),
            "ativa": False,
            "perfil": "solicitante",
            "nome_exibicao": nome.split()[0],
            "email_mascarado": _mascarar_email(email_normal),
            "aceite_pendente": False,
        }
        return self._desafio("cadastro", chave)

    def auth_confirmar_email(self, desafio_id: str, codigo: str) -> None:
        """Ativa a conta com o código fictício; 401 se o código não confere."""
        dados = self._conferir_codigo(desafio_id, codigo, "cadastro")
        self._contas()[dados["conta"]]["ativa"] = True

    def auth_reenviar_codigo(self, desafio_id: str) -> DesafioCodigo:
        """202 sempre; 429 se ainda não passou o tempo de espera deste `desafio_id`.

        Só renova (novo prazo, tentativas zeradas) o desafio que ainda vale: não usado e não vencido.
        Desafio usado, vencido ou inexistente recebe o mesmo 202, sem passar a valer.
        """
        desafios = self._secao("desafios")
        if desafio_id not in desafios:  # desafio que não existe: só conta o tempo (contrato)
            desafios[desafio_id] = {
                "tipo": None,
                "conta": None,
                "tentativas": 0,
                "usado": False,
                "expira_em": _iso(_agora()),
                "reenvio_em": _iso(_agora()),
            }
        dados = desafios[desafio_id]
        liberado = datetime.fromisoformat(dados["reenvio_em"].replace("Z", "+00:00"))
        agora = _agora()
        if agora < liberado:
            espera = max(1, int((liberado - agora).total_seconds() + 0.999))
            detalhe = "Aguarde para pedir outro código."
            raise self._erro(429, "muitas-requisicoes", "Muitas requisições", detalhe, None, espera)
        nova_validade = _iso(agora + timedelta(seconds=self.VALIDADE_CODIGO_S))
        dados["reenvio_em"] = _iso(agora + timedelta(seconds=self.ESPERA_REENVIO_S))
        vencido = agora > datetime.fromisoformat(dados["expira_em"].replace("Z", "+00:00"))
        self._registrar()
        if dados["usado"] or vencido:
            # 202 igual (sem enumeração), mas o desafio NÃO renova: o código continua sem valer.
            return {**self._resposta_desafio(desafio_id), "expira_em": nova_validade}
        dados.update(tentativas=0, expira_em=nova_validade)
        return self._resposta_desafio(desafio_id)

    def auth_login(self, login: str, senha: str) -> LoginResposta:
        """Senha certa → etapa 2fa; errada (ou conta não confirmada) → 401; muitas falhas → 429."""
        chave_login = self._chave_login(login)
        bloqueios = self._secao("bloqueios")
        agora = _agora()
        if chave_login in bloqueios and agora < bloqueios[chave_login]:
            espera = max(1, int((bloqueios[chave_login] - agora).total_seconds() + 0.999))
            raise self._erro(
                429, "muitas-requisicoes", "Muitas requisições", "Tente de novo mais tarde.", None, espera
            )
        chave = self._achar_conta(login)
        conta = self._contas().get(chave) if chave else None
        if conta is None or not conta["ativa"] or conta["senha"] != _resumo(senha):
            falhas = self._secao("falhas_login")
            falhas[chave_login] = falhas.get(chave_login, 0) + 1
            if falhas[chave_login] >= self.TENTATIVAS_LOGIN:
                falhas[chave_login] = 0
                bloqueios[chave_login] = agora + timedelta(seconds=self.BLOQUEIO_LOGIN_S)
            raise self._erro(401, "nao-autenticado", "Não autenticado", "Credenciais inválidas.")
        self._secao("falhas_login").pop(chave_login, None)
        desafio = self._desafio("2fa", chave)
        desafio["email_mascarado"] = conta["email_mascarado"]
        return {"etapa": "2fa", "desafio": desafio}

    def auth_verificar_2fa(self, desafio_id: str, codigo: str) -> Tokens:
        """Código fictício certo → tokens de uma sessão simulada da conta."""
        dados = self._conferir_codigo(desafio_id, codigo, "2fa")
        conta = self._contas()[dados["conta"]]
        tokens = self.entrar_como(conta["perfil"])
        tokens["access_token"] = f"{tokens['access_token']}.{uuid.uuid4().hex}"
        self._secao("sessoes")[tokens["access_token"]] = {
            "conta": dados["conta"],
            "nome_exibicao": conta["nome_exibicao"],
            "email_mascarado": conta["email_mascarado"],
            "aceite_pendente": conta["aceite_pendente"],
        }
        return tokens

    def auth_iniciar_recuperacao_senha(self, login: str) -> DesafioCodigo:
        """202 sempre, exista ou não a conta (sem enumeração)."""
        if not 5 <= len(login.strip()) <= 254:
            self._recusar_422([{"campo": "login", "mensagem": "Digite seu CPF ou e-mail."}])
        return self._desafio("recuperacao", self._achar_conta(login))

    def auth_redefinir_senha(self, desafio_id: str, codigo: str, nova_senha: str) -> None:
        """Troca a senha da conta e encerra as sessões dela."""
        self._recusar_422(self._erros_senha(nova_senha, "nova_senha"))
        dados = self._conferir_codigo(desafio_id, codigo, "recuperacao")
        self._contas()[dados["conta"]]["senha"] = _resumo(nova_senha)
        sessoes = self._secao("sessoes")
        for token in [t for t, s in sessoes.items() if s["conta"] == dados["conta"]]:
            del sessoes[token]

    def _consentimentos(self, versao: str | None = None) -> list[Consentimento]:
        return [
            {
                "id": f"00000000-0000-4000-9000-00000000000{indice}",
                "tipo": tipo,  # type: ignore[typeddict-item]
                "versao": versao or vigente,
                "aceito_em": "2026-12-01T13:00:00Z",
                "revogado_em": None,
            }
            for indice, (tipo, vigente) in enumerate(self.VERSOES_VIGENTES.items(), start=1)
        ]

    def titular_listar_consentimentos(self) -> list[Consentimento]:
        """Consentimentos fictícios: versão "1.0" enquanto o aceite estiver pendente, senão as vigentes."""
        self._perfil()
        sessao = self._secao("sessoes").get(self._token())
        return self._consentimentos("1.0" if sessao and sessao["aceite_pendente"] else None)

    def titular_aceitar_termos(self, aceite: AceiteTermos) -> list[Consentimento]:
        """Registra o aceite das versões vigentes; versão diferente → 409."""
        self._perfil()
        enviadas = {
            "termo_uso": aceite["termo_uso_versao"],
            "politica_privacidade": aceite["politica_privacidade_versao"],
        }
        if enviadas != self.VERSOES_VIGENTES:
            raise self._erro(409, "conflito", "Conflito", "As versões aceitas não são as vigentes.")
        sessao = self._secao("sessoes").get(self._token())
        if sessao:
            sessao["aceite_pendente"] = False
            self._contas()[sessao["conta"]]["aceite_pendente"] = False
        return self._consentimentos()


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
    estado_mock: EstadoMock | None = None,
) -> ClienteMock | ClienteHttp:
    """Cliente certo para o ambiente: `ClienteMock` com `MOCK=1`, senão `ClienteHttp` em `API_URL`.

    `obter_tokens` lê os tokens da sessão a cada chamada; `trava` é a trava de refresh da sessão.
    `estado_mock` só é usado pelo `ClienteMock` (contas, desafios e sessões simulados).
    """
    env = os.environ if ambiente is None else ambiente
    obter = obter_tokens or (lambda: None)
    if modo_mock(env):
        return ClienteMock(obter(), ao_registrar_correlacao=ao_registrar_correlacao, estado=estado_mock)
    return ClienteHttp(
        url_da_api(env),
        obter,
        guardar_tokens=guardar_tokens,
        trava=trava,
        ao_registrar_correlacao=ao_registrar_correlacao,
    )
