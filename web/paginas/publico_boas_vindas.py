"""S01 Boas-vindas (RF29). Pública.

Saudação, o que o assistente faz e não faz, cartões dos serviços (`GET /v1/servicos`, sem GERAL,
com `descricao` quando vier), perguntas de exemplo (`Servico.perguntas_exemplo`, só as do catálogo;
lista vazia → aviso de pendente, dados do Squad Dados na #105), privacidade e leitura dos termos
(`GET /v1/termos/vigentes`). O aviso de protótipo é o último bloco (desenhado pelo `Inicio.py`).

Dado da API (tag, descrição, tipo de atendimento) vai para `st.text`; em rótulo de botão, escapado.
"""

import streamlit as st
from cliente_api import ErroApi, Servico
from componentes import sessao
from componentes.layout import mostrar_erro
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
COLUNAS = 3


def _ir_para_entrar(acao: AcaoIntencao, servico: Servico, pergunta: str | None = None) -> None:
    sessao.guardar_intencao(acao, servico["codigo"], pergunta)
    st.switch_page("paginas/publico_entrar.py")


def _cartao(servico: Servico) -> None:
    tag = servico["tag"]
    with st.container(border=True, key=f"sx_cartao_{servico['codigo']}"):
        st.text(tag)  # 1º texto do cartão: o CSS (portal.css) põe em destaque
        if servico.get("descricao"):
            st.text(servico["descricao"])
        with st.container(key=f"sx_tipo_{servico['codigo']}"):
            st.text(servico["tipo_atendimento"])
        rotulo = escapar_markdown(tag)
        if st.button(f"Perguntar sobre {rotulo}", key=f"bv_perguntar_{servico['codigo']}"):
            _ir_para_entrar("perguntar", servico)
        if servico["aceita_solicitacao_formal"] and st.button(
            f"Fazer pedido formal: {rotulo}", key=f"bv_pedido_{servico['codigo']}"
        ):
            _ir_para_entrar("pedido_formal", servico)


with st.container(key="sx_hero"):
    st.title("Tire suas dúvidas sobre serviços da SEPLAG-MT")
    st.write(
        "Um assistente virtual que responde com base em documentos oficiais e mostra de onde tirou "
        "cada informação."
    )
    with st.container(key="sx_acoes_hero"):
        acoes = st.columns(2)
        with acoes[0]:
            st.page_link("paginas/publico_cadastro.py", label="Criar conta", icon=":material/person_add:")
        with acoes[1]:
            st.page_link("paginas/publico_entrar.py", label="Entrar", icon=":material/login:")

faz, nao_faz = st.columns(2)
with faz, st.container(key="sx_faz"):
    st.markdown("**O que o assistente faz**")
    st.markdown("\n".join(f"- {item}" for item in FAZ))  # lista de verdade para o leitor de tela
with nao_faz, st.container(key="sx_nao_faz"):
    st.markdown("**O que ele não faz**")
    st.markdown("\n".join(f"- {item}" for item in NAO_FAZ))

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
    for inicio in range(0, len(cartoes), COLUNAS):
        for coluna, servico in zip(st.columns(COLUNAS), cartoes[inicio : inicio + COLUNAS], strict=False):
            with coluna:
                _cartao(servico)

coluna_exemplos, coluna_privacidade = st.columns(2, gap="large")
with coluna_exemplos, st.container(border=True, key="sx_cartao_exemplos"):
    st.header("Perguntas de exemplo", divider=False)
    exemplos = [(s, p) for s in servicos for p in s.get("perguntas_exemplo") or []]
    if not exemplos:
        st.info(TEXTO_PERGUNTAS_PENDENTES, icon=":material/schedule:")
    for indice, (servico, pergunta) in enumerate(exemplos):
        # A pergunta vem do catálogo: rótulo escapado; vai para o Assistente (#66) depois do login (S04).
        if st.button(escapar_markdown(pergunta), key=f"bv_exemplo_{servico['codigo']}_{indice}"):
            _ir_para_entrar("perguntar", servico, pergunta)

with coluna_privacidade, st.container(border=True, key="sx_cartao_privacidade"):
    st.header("Sua privacidade", divider=False)
    st.write(TEXTO_PRIVACIDADE)
    links_documentos(vigentes_ou_nada())
