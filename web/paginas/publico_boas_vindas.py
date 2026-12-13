"""S01 Boas-vindas (RF29). Pública.

Saudação, o que o assistente faz e não faz, cartões dos serviços (`GET /v1/servicos`, sem GERAL,
com `descricao` quando vier), perguntas de exemplo (`Servico.perguntas_exemplo`, só as do catálogo;
lista vazia → aviso de pendente, dados do Squad Dados na #105), privacidade e leitura dos termos
(`GET /v1/termos/vigentes`). O aviso de protótipo é o último bloco (desenhado pelo `Inicio.py`).

Visual do protótipo aprovado (#124): destaque, grade de cartões com ícone, painel "Precisa de ajuda?"
e as seções obrigatórias (RF29) em painéis brancos (`componentes/portal.py`).

Dado da API (tag) vai escapado no rótulo do botão do cartão.
"""

import streamlit as st
from cliente_api import ErroApi, Servico
from componentes import sessao
from componentes.layout import mostrar_erro
from componentes.portal import acoes_destaque, cartao, destaque, grade, icone_servico, painel
from componentes.sessao import AcaoIntencao
from componentes.termos import links_documentos, vigentes_ou_nada
from componentes.texto import escapar_markdown

FAZ = (
    "Responde dúvidas com citação da fonte",
    "Registra pedidos formais com protocolo",
    "Mostra o andamento dos seus pedidos",
    "Lê as respostas em voz alta",
)
NAO_FAZ = (
    "Não emite holerite, comprovante ou margem consignável",
    "Não altera cadastro, não concede licença nem progressão",
    "Não substitui os canais oficiais",
)
# Pendente enquanto o catálogo não traz `perguntas_exemplo` (Squad Dados, #105).
TEXTO_PERGUNTAS_PENDENTES = (
    "As perguntas de exemplo vão aparecer aqui quando vierem do acervo, com fonte. "
    "Enquanto isso, entre e escreva sua dúvida no assistente."
)
TEXTO_PRIVACIDADE = (
    "Neste protótipo, use só dados fictícios. Não informe dados reais seus ou de outras pessoas."
)


def _ir_para_entrar(acao: AcaoIntencao, servico: Servico, pergunta: str | None = None) -> None:
    sessao.guardar_intencao(acao, servico["codigo"], pergunta)
    st.switch_page("paginas/publico_entrar.py")


def _dica(servico: Servico, rotulo: str) -> str:
    """Dica do cartão (passar o mouse ou focar): a ação e, se vier, a descrição do serviço, escapada."""
    descricao = servico.get("descricao")
    return f"Perguntar sobre {rotulo}" + (f". {escapar_markdown(descricao)}" if descricao else "")


def _cartao(servico: Servico) -> None:
    """Cartão do protótipo (`.tile`): o cartão inteiro é o botão "perguntar" (ícone + nome).

    Só os serviços que aceitam pedido formal ganham o link pequeno "Pedido formal" (item 7, #124).
    A descrição vai para a dica do cartão; o tipo de atendimento fica fora (grade sem poluição).
    O nome vem da API: no rótulo do botão vai escapado (nunca vira markdown).
    """
    codigo = servico["codigo"]
    rotulo = escapar_markdown(servico["tag"])
    with cartao(codigo):
        if st.button(
            rotulo,
            key=f"bv_perguntar_{codigo}",
            icon=icone_servico(codigo),
            help=_dica(servico, rotulo),
            width="stretch",
        ):
            _ir_para_entrar("perguntar", servico)
        if servico["aceita_solicitacao_formal"] and st.button(
            "Pedido formal", key=f"bv_pedido_{codigo}", type="tertiary", help=f"Fazer pedido formal: {rotulo}"
        ):
            _ir_para_entrar("pedido_formal", servico)


with destaque():
    st.title("Tire suas dúvidas sobre serviços da SEPLAG-MT")
    st.write(
        "Um assistente virtual que responde com base em documentos oficiais e mostra de onde tirou "
        "cada informação."
    )
    with acoes_destaque():
        with st.container(key="sx_cta_primaria"):
            st.page_link("paginas/publico_cadastro.py", label="Criar conta", icon=":material/person_add:")
        with st.container(key="sx_cta_secundaria"):
            st.page_link("paginas/publico_entrar.py", label="Entrar", icon=":material/login:")

st.header("Serviços", divider=False)
servicos: list[Servico] = []
try:
    with st.spinner("Carregando serviços..."):
        servicos = sessao.cliente().listar_servicos()
except ErroApi as erro:
    if mostrar_erro("Não conseguimos carregar a lista de serviços.", erro, chave="servicos_tentar"):
        st.rerun()
else:
    # GERAL é assunto do chat, não serviço: não vira cartão (wireframes §1.6).
    cartoes = [s for s in servicos if s["codigo"] != "GERAL"]
    if not cartoes:
        st.info("Os serviços estão sendo atualizados. Você ainda pode conversar com o assistente.")
    with grade("servicos"):
        for servico in cartoes:
            _cartao(servico)

with painel("ajuda"):
    st.markdown("**Precisa de ajuda?**")
    st.write("Converse com o assistente virtual para obter orientações.")
    if st.button("Acessar assistente virtual", key="bv_assistente", type="primary"):
        st.switch_page("paginas/publico_entrar.py")

faz, nao_faz = st.columns(2)
with faz, painel("faz"):
    st.markdown(":green[:material/check_circle:] **O que o assistente faz**")
    st.markdown("\n".join(f"- {item}" for item in FAZ))  # lista de verdade para o leitor de tela
with nao_faz, painel("nao_faz"):
    st.markdown(":orange[:material/block:] **O que ele não faz**")
    st.markdown("\n".join(f"- {item}" for item in NAO_FAZ))

coluna_exemplos, coluna_privacidade = st.columns(2)
with coluna_exemplos, painel("exemplos"):
    st.header("Perguntas de exemplo", divider=False)
    exemplos = [(s, p) for s in servicos for p in s.get("perguntas_exemplo") or []]
    if not exemplos:
        st.info(TEXTO_PERGUNTAS_PENDENTES, icon=":material/schedule:")
    for indice, (servico, pergunta) in enumerate(exemplos):
        # A pergunta vem do catálogo: rótulo escapado; vai para o Assistente (#66) depois do login (S04).
        if st.button(escapar_markdown(pergunta), key=f"bv_exemplo_{servico['codigo']}_{indice}"):
            _ir_para_entrar("perguntar", servico, pergunta)
with coluna_privacidade, painel("privacidade"):
    st.header("Sua privacidade", divider=False)
    st.write(TEXTO_PRIVACIDADE)
    links_documentos(vigentes_ou_nada())
