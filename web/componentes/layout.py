"""Layout base: barra lateral na ordem D5, mensagens do topo e estados comuns das páginas.

Ordem da barra lateral (fluxos D5, wireframes §1.2): (0) link de salto (pendente ADR #85, ainda não
existe), (1) logo SEPLAG + Governo de MT com a faixa de protótipo (#121) e nome do produto,
(2) sino, (3) nova conversa e conversas recentes
(só na página Assistente, issue #66), (4) menu por permissão, (5) acessibilidade e Ajuda,
(6) conta e Sair. Com aceite de termos pendente (S07), só ficam (1), (5) acessibilidade e (6).
O menu é desenhado com `st.page_link`, porque o `st.navigation` fica com
`position="hidden"` para a ordem de leitura ser a do D5.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping

import streamlit as st
from cliente_api import ErroApi, UsuarioSessao, modo_mock
from estilo.preferencias import PreferenciasAcessibilidade
from streamlit.navigation.page import StreamlitPage

from componentes import sessao
from componentes.acessibilidade import painel_acessibilidade
from componentes.marca import logo_com_aviso
from componentes.navegacao import AJUDA, NOME_PRODUTO, NOTIFICACOES, Acesso, DefinicaoPagina, menu

TEXTO_MOCK = "Modo de teste (MOCK): dados fictícios, sem API de verdade."
TEXTO_SEM_PERMISSAO = "Você não tem acesso a esta área. Se precisar, fale com o administrador."
TEXTO_PRECISA_ENTRAR = "Entre na sua conta para abrir esta página."

Paginas = Mapping[str, StreamlitPage]


def rotulo_sino(nao_lidas: int | None) -> str:
    """Texto do sino: "Notificações (N)"; só "Notificações" com zero ou quando a contagem falhou."""
    return f"Notificações ({nao_lidas})" if nao_lidas else "Notificações"


def _contar_nao_lidas() -> int | None:
    try:
        return sessao.cliente().contar_notificacoes_nao_lidas()
    except ErroApi:
        return None


def barra_lateral(paginas: Paginas, usuario: UsuarioSessao | None, prefs: PreferenciasAcessibilidade) -> None:
    """Desenha a barra lateral inteira. `paginas` liga o arquivo de cada página ao `st.Page`."""
    permissoes: Collection[str] | None = None if usuario is None else usuario["permissoes"]
    # Aceite pendente (S07): sem sino, sem menu e sem Ajuda; a pessoa só pode aceitar ou sair.
    so_aceite = bool(sessao.aceites_pendentes())
    with st.sidebar:
        # (1) Logo sempre com a faixa de protótipo, depois o nome do produto
        logo_com_aviso()
        st.markdown(f"**{NOME_PRODUTO}**")
        if modo_mock():
            st.caption(f":material/science: {TEXTO_MOCK}")
        # (2) Sino, só depois do login
        if usuario is not None and not so_aceite:
            st.page_link(
                paginas[NOTIFICACOES.arquivo],
                label=rotulo_sino(_contar_nao_lidas()),
                icon=":material/notifications:",
            )
        # (3) "+ Nova conversa" e "Conversas recentes": só na página Assistente (issue #66).
        # (4) Menu por permissão
        for secao, definicoes in ({} if so_aceite else menu(permissoes)).items():
            if secao:
                st.markdown(f"**{secao}**")
            for definicao in definicoes:
                st.page_link(paginas[definicao.arquivo], label=definicao.titulo, icon=definicao.icone)
        # (5) Acessibilidade e Ajuda
        painel_acessibilidade(prefs)
        if not so_aceite:
            st.page_link(paginas[AJUDA.arquivo], label=AJUDA.titulo, icon=AJUDA.icone)
        # (6) Conta e Sair
        if usuario is not None:
            st.text(f"Conectado como {usuario['nome_exibicao']}")
            st.button("Sair", icon=":material/logout:", on_click=sessao.encerrar, key="botao_sair")


def mostrar_mensagem_topo() -> None:
    """Mensagem agendada (entrar, sair, salvar...) fixa no topo, repetida num toast (§1.4)."""
    mensagem = sessao.consumir_mensagem()
    if mensagem is None:
        return
    tipo, texto = mensagem
    {"sucesso": st.success, "erro": st.error, "info": st.info}[tipo](texto)
    st.toast(texto)


def mostrar_bloqueio(situacao: Acesso, definicao: DefinicaoPagina, paginas: Paginas, inicial: str) -> None:
    """Estado da página quando ela não pode ser mostrada (wireframes §1.4, fluxos §8)."""
    st.title(definicao.titulo)
    if situacao == "sem_permissao":
        st.warning(TEXTO_SEM_PERMISSAO, icon=":material/warning:")
        st.page_link(paginas[inicial], label="Ir para a página inicial", icon=":material/home:")
    elif situacao == "precisa_entrar":
        st.warning(TEXTO_PRECISA_ENTRAR, icon=":material/lock:")
        st.page_link(paginas["paginas/publico_entrar.py"], label="Entrar", icon=":material/login:")
    elif situacao == "ja_conectado":
        st.info(definicao.mensagem_conectado, icon=":material/info:")
        st.page_link(paginas[inicial], label="Ir para a página inicial", icon=":material/home:")


def pagina_em_construcao(titulo: str, descricao: str, issue: int) -> None:
    """Placeholder do esqueleto: título único, frase do que se faz aqui e a issue que constrói a tela."""
    st.title(titulo)
    st.caption(descricao)
    st.info(f"Em construção — issue #{issue}.", icon=":material/construction:")


def mostrar_erro(causa: str, erro: ErroApi, chave: str) -> bool:
    """Estado de erro (§1.4): causa simples, "Tentar de novo" e código para suporte se for técnico.

    Devolve True quando a pessoa clica em "Tentar de novo" (a página repete a chamada).
    """
    st.error(causa, icon=":material/error:")
    if erro.tecnico and erro.codigo_suporte:
        st.caption(f"Código para suporte: {erro.codigo_suporte}. Informe este código em Ajuda.")
    return st.button("Tentar de novo", key=chave, icon=":material/refresh:")
