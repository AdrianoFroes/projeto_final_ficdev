"""Estado da sessão (`st.session_state`) e acesso ao `cliente_api`.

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
| `s20_*` | valores dos controles do painel de acessibilidade. |

As permissões são lidas UMA vez, no login (`iniciar`), e guardadas em `sessao_usuario`; o menu não
chama `GET /v1/auth/eu` a cada execução. Mudança de papel vale a partir do próximo login.

Ao sair, só os tokens, o usuário e o que é da conta são apagados; as preferências de
acessibilidade e os rascunhos ficam (wireframes §1.5, item 14).
"""

from __future__ import annotations

import contextlib
import threading
from typing import Literal

import streamlit as st
from cliente_api import ClienteHttp, ClienteMock, ErroApi, Tokens, UsuarioSessao, criar_cliente

CHAVE_TOKENS = "sessao_tokens"
CHAVE_USUARIO = "sessao_usuario"
CHAVE_PREFERENCIAS = "preferencias_acessibilidade"
CHAVE_MENSAGEM = "mensagem_topo"
CHAVE_IR_INICIO = "ir_para_pagina_inicial"
CHAVE_CORRELACAO = "ultimo_correlation_id"
CHAVE_TRAVA_REFRESH = "sessao_trava_refresh"

# Protege só a CRIAÇÃO da trava de cada sessão (setdefault do session_state não é atômico).
_CRIACAO_TRAVA = threading.Lock()

TipoMensagem = Literal["sucesso", "erro", "info"]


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
    )


def usuario() -> UsuarioSessao | None:
    """Usuário da sessão, ou None se ninguém entrou."""
    return st.session_state.get(CHAVE_USUARIO)


def permissoes() -> list[str] | None:
    """Permissões da sessão (D1), ou None se ninguém entrou."""
    atual = usuario()
    return None if atual is None else list(atual["permissoes"])


def iniciar(tokens: Tokens) -> UsuarioSessao:
    """Guarda os tokens, lê `GET /v1/auth/eu` e pede a troca para a página inicial.

    Levanta `ErroApi` se a API recusar; nesse caso a sessão fica limpa.
    """
    _guardar_tokens(tokens)
    try:
        dados = cliente().auth_eu()
    except ErroApi:
        _guardar_tokens(None)
        raise
    st.session_state[CHAVE_USUARIO] = dados
    # TODO(#65): aceites_pendentes leva à S07 como único destino
    st.session_state[CHAVE_IR_INICIO] = True
    return dados


def encerrar() -> None:
    """Sai da conta: avisa a API (falha não impede a saída) e apaga só o que é da sessão."""
    if CHAVE_TOKENS in st.session_state:
        # A web descarta os tokens de qualquer jeito; o access token expira em 15 min.
        with contextlib.suppress(ErroApi):
            cliente().sair()
    _guardar_tokens(None)
    definir_mensagem("sucesso", "Você saiu da sua conta.")
    st.session_state[CHAVE_IR_INICIO] = True


def definir_mensagem(tipo: TipoMensagem, texto: str) -> None:
    """Agenda uma mensagem para o topo da próxima execução (fixa + toast, wireframes §1.4)."""
    st.session_state[CHAVE_MENSAGEM] = (tipo, texto)


def consumir_mensagem() -> tuple[TipoMensagem, str] | None:
    """Tira a mensagem agendada (mostrada uma vez)."""
    return st.session_state.pop(CHAVE_MENSAGEM, None)


def consumir_ir_inicio() -> bool:
    """True uma vez depois de entrar ou sair."""
    return bool(st.session_state.pop(CHAVE_IR_INICIO, False))
