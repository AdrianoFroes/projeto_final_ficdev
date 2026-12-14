"""S04–S07 Entrar. Pública. Placeholder do esqueleto (#20); a tela é da issue #65.

Com `MOCK=1` (e SÓ nele) há um atalho de teste "Entrar como (MOCK)" com os 7 perfis de docs/01 §5:
ele pede tokens fictícios ao `ClienteMock` e lê as permissões do mock de `GET /v1/auth/eu`.
"""

import streamlit as st
from cliente_api import PERFIS, ClienteMock, ErroApi, modo_mock
from componentes import sessao
from componentes.layout import pagina_em_construcao

ROTULOS_PERFIL = {
    "solicitante": "Solicitante",
    "atendente": "Atendente",
    "revisor": "Revisor",
    "gestor": "Gestor",
    "curador_acervo": "Curador do acervo",
    "auditor": "Auditor",
    "admin": "Administrador",
}


def _entrar_mock() -> None:
    if not modo_mock():  # defesa extra: o atalho nunca funciona fora do MOCK
        return
    perfil = st.session_state.get("mock_perfil")
    try:
        sessao.iniciar(ClienteMock.entrar_como(perfil))
    except (ErroApi, ValueError):
        sessao.definir_mensagem("erro", "Não foi possível entrar com este perfil de teste.")
        return
    sessao.definir_mensagem("sucesso", f"Você entrou como {ROTULOS_PERFIL[perfil]} (MOCK).")


pagina_em_construcao("Entrar", "Entre com seu CPF ou e-mail e sua senha.", issue=65)

if modo_mock():
    with st.container(border=True):
        st.warning(
            "MODO DE TESTE (MOCK). Este atalho só existe com MOCK=1 e não é um login de verdade. "
            "Os dados são fictícios.",
            icon=":material/science:",
        )
        st.selectbox(
            "Entrar como (MOCK)",
            options=PERFIS,
            format_func=lambda perfil: ROTULOS_PERFIL[perfil],
            key="mock_perfil",
        )
        st.button("Entrar com este perfil (MOCK)", on_click=_entrar_mock, key="mock_entrar", type="primary")
