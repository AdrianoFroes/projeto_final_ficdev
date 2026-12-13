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
| `mock_estado` | Só com `MOCK=1`: contas, desafios e sessões do `ClienteMock` (sem CPF/e-mail/senha). |
| `intencao_pos_login` | `{"acao", "servico"}` do cartão da S01; para o Assistente (#66) e o pedido (#67). |
| `cadastro_etapa`, `_desafio`, `_erros`, `_aviso` | Etapas S02–S03 (D3): etapa, desafio, erros, aviso. |
| `cadastro_rascunho`, `cadastro_cpf_mascarado` | Nome e e-mail para "Voltar e corrigir"; CPF já mascarado. |
| `entrar_etapa`, `_desafio`, `_tentativas`, `_erros`, `_aviso` | Etapas S04–S06 (D3). |
| `entrar_identificacao` | CPF ou e-mail digitado na S06 (medidor de senha e reenvio). |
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
from typing import Literal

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

TipoMensagem = Literal["sucesso", "erro", "info"]


def _guardar_tokens(tokens: Tokens | None) -> None:
    if tokens is None:
        st.session_state.pop(CHAVE_TOKENS, None)
        st.session_state.pop(CHAVE_USUARIO, None)
    else:
        st.session_state[CHAVE_TOKENS] = tokens


def _guardar_correlacao(correlation_id: str) -> None:
    st.session_state[CHAVE_CORRELACAO] = correlation_id


def cliente() -> ClienteMock | ClienteHttp:
    """Cliente da API com os tokens da sessão; renovação e correlation_id voltam para a sessão."""
    return criar_cliente(
        st.session_state.get(CHAVE_TOKENS),
        ao_renovar_tokens=_guardar_tokens,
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


def guardar_intencao(acao: Literal["perguntar", "pedido_formal"], servico: str) -> None:
    """Guarda o que a pessoa escolheu na S01 para depois do login (fluxos §4.1)."""
    st.session_state[CHAVE_INTENCAO] = {"acao": acao, "servico": servico}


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
