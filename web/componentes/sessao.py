r"""Estado da sessão (`st.session_state`) e acesso ao `cliente_api`.

Chaves documentadas (todas definidas aqui; nenhuma outra parte da web inventa chave de sessão):

| Chave | Conteúdo |
|---|---|
| `sessao_tokens` | `Tokens` do login. Só aqui: nunca na URL, nunca em log. |
| `sessao_usuario` | `UsuarioSessao` de `GET /v1/auth/eu` (monta o menu pelas permissões). |
| `preferencias_acessibilidade` | `PreferenciasAcessibilidade` da S20 (ver `componentes/acessibilidade.py`). |
| `mensagem_topo` | `(tipo, texto)` mostrado uma vez no topo da área principal + toast (wireframes §1.4). |
| `ir_para_pagina_inicial` | `True`: o `Inicio.py` vai para a página inicial (depois de entrar ou sair). |
| `ultimo_correlation_id` | correlation_id da última chamada à API ("código para suporte" na Ajuda). |
| `sessao_trava_refresh` | `threading.Lock` da sessão: serializa o `POST /v1/auth/refresh` (RNF-SEG-04). |
| `mock_estado` | Só com `MOCK=1`: contas, desafios e sessões do `ClienteMock` (sem CPF/e-mail/senha). |
| `intencao_pos_login` | `IntencaoPosLogin` da S01 (cartão ou pergunta de exemplo), para #66 e #67. |
| `termos_vigentes` | `{tipo: TermoVigente}` de `GET /v1/termos/vigentes`, lido uma vez (`termos.py`). |
| `cadastro_etapa`, `_desafio`, `_erros`, `_aviso` | Etapas S02–S03 (D3): etapa, desafio, erros, aviso. |
| `cadastro_rascunho`, `cadastro_cpf_mascarado` | Nome e e-mail para "Voltar e corrigir"; CPF já mascarado. |
| `entrar_etapa`, `_desafio`, `_tentativas`, `_erros`, `_aviso` | Etapas S04–S06 (D3). |
| `entrar_identificacao` | CPF ou e-mail digitado na S06 (só para o medidor); some ao voltar à S04. |
| `aceite_aviso`, `aceite_erros` | Aviso do topo e caixas não marcadas da S07. |
| `campos_a_limpar` | Campos a esvaziar no começo da próxima execução (ex.: senha depois de um 401). |
| `cadastro_*`, `entrar_*`, `recuperar_*`, `aceite_*` | Campos de S02–S07 (CPF e senhas saem ao fim). |
| `s20_*` | valores dos controles do painel de acessibilidade. |

As permissões são lidas UMA vez, no login (`iniciar`), e guardadas em `sessao_usuario`; o menu não
chama `GET /v1/auth/eu` a cada execução. Mudança de papel vale a partir do próximo login.

Ao sair, só os tokens, o usuário e o que é da conta são apagados; as preferências de
acessibilidade e os rascunhos ficam (wireframes §1.5, item 14).
"""

from __future__ import annotations

import contextlib
import os
import threading
from collections.abc import Mapping
from typing import Literal, NotRequired, TypedDict

import streamlit as st
from cliente_api import (
    AceitePendente,
    ClienteHttp,
    ClienteMock,
    ErroApi,
    Tokens,
    UsuarioSessao,
    criar_cliente,
    modo_mock,
)

CHAVE_TOKENS = "sessao_tokens"
CHAVE_USUARIO = "sessao_usuario"
CHAVE_PREFERENCIAS = "preferencias_acessibilidade"
CHAVE_MENSAGEM = "mensagem_topo"
CHAVE_IR_INICIO = "ir_para_pagina_inicial"
CHAVE_CORRELACAO = "ultimo_correlation_id"
CHAVE_MOCK_ESTADO = "mock_estado"
CHAVE_INTENCAO = "intencao_pos_login"
CHAVE_CAMPOS_A_LIMPAR = "campos_a_limpar"
CHAVE_TERMOS = "termos_vigentes"
CHAVE_TRAVA_REFRESH = "sessao_trava_refresh"

# Protege só a CRIAÇÃO da trava de cada sessão (setdefault do session_state não é atômico).
_CRIACAO_TRAVA = threading.Lock()

TipoMensagem = Literal["sucesso", "erro", "info"]
AcaoIntencao = Literal["perguntar", "pedido_formal"]


class IntencaoPosLogin(TypedDict):
    """O que a pessoa escolheu na S01 antes de entrar (fluxos §4.1)."""

    acao: AcaoIntencao
    servico: str
    pergunta: NotRequired[str]  # pergunta de exemplo clicada (texto do catálogo, sem edição)


def _guardar_tokens(tokens: Tokens | None) -> None:
    if tokens is None:
        st.session_state.pop(CHAVE_TOKENS, None)
        st.session_state.pop(CHAVE_USUARIO, None)
    else:
        st.session_state[CHAVE_TOKENS] = tokens


def _obter_tokens() -> Tokens | None:
    return st.session_state.get(CHAVE_TOKENS)


def _guardar_correlacao(correlation_id: str) -> None:
    st.session_state[CHAVE_CORRELACAO] = correlation_id


def _trava_refresh() -> threading.Lock:
    """A trava de refresh desta sessão (criada na primeira vez; vive e morre com a sessão)."""
    with _CRIACAO_TRAVA:
        trava = st.session_state.get(CHAVE_TRAVA_REFRESH)
        if trava is None:
            trava = threading.Lock()
            st.session_state[CHAVE_TRAVA_REFRESH] = trava
        return trava


def cliente() -> ClienteMock | ClienteHttp:
    """Cliente da API ligado à sessão.

    O cliente não guarda cópia dos tokens: lê `sessao_tokens` a cada chamada, grava a renovação
    lá e renova dentro da trava da sessão, então vários clientes da mesma página fazem um único
    refresh (o refresh token é de uso único, RNF-SEG-04).
    """
    return criar_cliente(
        _obter_tokens,
        guardar_tokens=_guardar_tokens,
        trava=_trava_refresh(),
        ao_registrar_correlacao=_guardar_correlacao,
        estado_mock=st.session_state.setdefault(CHAVE_MOCK_ESTADO, {}) if modo_mock() else None,
    )


def usuario() -> UsuarioSessao | None:
    """Usuário da sessão, ou None se ninguém entrou."""
    return st.session_state.get(CHAVE_USUARIO)


def permissoes() -> list[str] | None:
    """Permissões da sessão (D1), ou None se ninguém entrou."""
    atual = usuario()
    return None if atual is None else list(atual["permissoes"])


def aceites_pendentes() -> list[AceitePendente]:
    """Documentos ainda não aceitos pela sessão (ausente = nenhum). Não vazio: S07 é o único destino."""
    atual = usuario()
    return list((atual or {}).get("aceites_pendentes") or [])


VARIAVEL_PERFIL_MOCK = "MOCK_ENTRAR_COMO"
# As 3 visões da demonstração (protótipo e PDF) → papel do contrato. O analista é o revisor, que
# edita a minuta e aprova (docs/01 §5); o atendente segue disponível pelo nome do papel.
VISOES_MOCK: dict[str, str] = {"cidadao": "solicitante", "analista": "revisor", "gestor": "gestor"}
CHAVE_MOCK_AUTOMATICO = "mock_entrada_automatica_feita"


def entrar_automatico_mock(ambiente: Mapping[str, str] | None = None) -> bool:
    """Atalho de desenvolvimento: com `MOCK=1` e `MOCK_ENTRAR_COMO=<perfil>`, entra sozinho.

    Aceita as visões `cidadao`, `analista` e `gestor` ou o nome de um papel do contrato.

    Só no MOCK (que é recusado com `AMBIENTE=producao`) e uma vez por sessão do navegador: depois de
    "Sair da conta" a pessoa continua fora. Perfil desconhecido é ignorado (fica a tela pública).
    Devolve True quando abriu a sessão.
    """
    env = os.environ if ambiente is None else ambiente
    pedido = env.get(VARIAVEL_PERFIL_MOCK, "").strip().lower()
    perfil = VISOES_MOCK.get(pedido, pedido)
    if (
        not perfil
        or not modo_mock(env)
        or usuario() is not None
        or st.session_state.get(CHAVE_MOCK_AUTOMATICO)
    ):
        return False
    st.session_state[CHAVE_MOCK_AUTOMATICO] = True
    try:
        iniciar(ClienteMock.entrar_como(perfil))
    except (ErroApi, ValueError):
        return False
    return True


def iniciar(tokens: Tokens) -> UsuarioSessao:
    """Guarda os tokens e lê `GET /v1/auth/eu`.

    Sem aceite pendente, pede a troca para a página inicial (D4). Com aceite pendente, a sessão
    fica na página Entrar, que mostra a S07; o `Inicio.py` devolve qualquer outra página para lá
    até o aceite (fluxos §3.2 e §4.1). Levanta `ErroApi` se a API recusar; a sessão fica limpa.
    """
    _guardar_tokens(tokens)
    try:
        dados = atualizar_usuario()
    except ErroApi:
        _guardar_tokens(None)
        raise
    if not aceites_pendentes():
        st.session_state[CHAVE_IR_INICIO] = True
    return dados


def atualizar_usuario() -> UsuarioSessao:
    """Relê `GET /v1/auth/eu` e guarda na sessão (depois do login e do aceite dos termos)."""
    dados = cliente().auth_eu()
    st.session_state[CHAVE_USUARIO] = dados
    return dados


def concluir_aceite() -> None:
    """Depois do aceite: relê a sessão e, se não falta nada, vai para a página inicial (D4)."""
    atualizar_usuario()
    if not aceites_pendentes():
        st.session_state[CHAVE_IR_INICIO] = True


def guardar_intencao(acao: AcaoIntencao, servico: str, pergunta: str | None = None) -> None:
    """Guarda o que a pessoa escolheu na S01 para depois do login (fluxos §4.1)."""
    intencao: IntencaoPosLogin = {"acao": acao, "servico": servico}
    if pergunta:
        intencao["pergunta"] = pergunta
    st.session_state[CHAVE_INTENCAO] = intencao


def agendar_limpeza(*chaves: str) -> None:
    """Esvazia estes campos no começo da próxima execução (um campo já desenhado não pode mudar)."""
    pendentes = st.session_state.setdefault(CHAVE_CAMPOS_A_LIMPAR, [])
    pendentes.extend(chaves)


def aplicar_limpeza() -> None:
    """Chame antes de desenhar os campos: apaga os valores agendados por `agendar_limpeza`."""
    for chave in st.session_state.pop(CHAVE_CAMPOS_A_LIMPAR, []):
        st.session_state.pop(chave, None)


def encerrar() -> None:
    """Sai da conta: avisa a API (falha não impede a saída) e apaga só o que é da sessão."""
    if CHAVE_TOKENS in st.session_state:
        # A web descarta os tokens de qualquer jeito; o access token expira em 15 min.
        with contextlib.suppress(ErroApi):
            cliente().sair()
    _guardar_tokens(None)
    limpar_fluxos_de_entrada()
    definir_mensagem("sucesso", "Você saiu da sua conta.")
    st.session_state[CHAVE_IR_INICIO] = True


PREFIXOS_FLUXO_ENTRADA = ("cadastro_", "entrar_", "recuperar_", "aceite_")


def limpar_fluxos_de_entrada() -> None:
    """Apaga etapas e campos de S02–S07 (depois de entrar ou sair, nada fica para trás)."""
    for chave in [c for c in st.session_state if str(c).startswith(PREFIXOS_FLUXO_ENTRADA)]:
        del st.session_state[chave]


def definir_mensagem(tipo: TipoMensagem, texto: str) -> None:
    """Agenda uma mensagem para o topo da próxima execução (fixa + toast, wireframes §1.4)."""
    st.session_state[CHAVE_MENSAGEM] = (tipo, texto)


def consumir_mensagem() -> tuple[TipoMensagem, str] | None:
    """Tira a mensagem agendada (mostrada uma vez)."""
    return st.session_state.pop(CHAVE_MENSAGEM, None)


def consumir_ir_inicio() -> bool:
    """True uma vez depois de entrar ou sair."""
    return bool(st.session_state.pop(CHAVE_IR_INICIO, False))
