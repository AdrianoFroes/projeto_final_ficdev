"""S01 Boas-vindas (RF29). Pública.

Saudação, o que o assistente faz e não faz, cartões dos serviços (`GET /v1/servicos`, sem GERAL),
perguntas de exemplo (pendentes: o contrato ainda não as fornece, lacuna L15 no handoff #84),
privacidade e links dos termos. O aviso de protótipo é o último bloco (desenhado pelo `Inicio.py`).

Dado da API (tag, tipo de atendimento) vai para `st.text`; em rótulo de botão, entra escapado.
"""

import streamlit as st
from cliente_api import ErroApi, Servico
from componentes import sessao
from componentes.layout import mostrar_erro
from componentes.termos import links_documentos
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
TEXTO_PERGUNTAS_PENDENTES = (
    "As perguntas de exemplo vão aparecer aqui quando vierem do acervo, com fonte. "
    "Enquanto isso, entre e escreva sua dúvida no assistente."
)
TEXTO_PRIVACIDADE = (
    "Neste protótipo, use só dados fictícios. Não informe dados reais seus ou de outras pessoas."
)
COLUNAS = 3


def _ir_para_entrar(acao: str, servico: Servico) -> None:
    sessao.guardar_intencao(acao, servico["codigo"])  # type: ignore[arg-type]
    st.switch_page("paginas/publico_entrar.py")


def _cartao(servico: Servico) -> None:
    tag = servico["tag"]
    with st.container(border=True):
        st.text(tag)
        st.text(servico["tipo_atendimento"])
        rotulo = escapar_markdown(tag)
        if st.button(f"Perguntar sobre {rotulo}", key=f"bv_perguntar_{servico['codigo']}"):
            _ir_para_entrar("perguntar", servico)
        if servico["aceita_solicitacao_formal"] and st.button(
            f"Fazer pedido formal: {rotulo}", key=f"bv_pedido_{servico['codigo']}"
        ):
            _ir_para_entrar("pedido_formal", servico)


st.title("Tire suas dúvidas sobre serviços da SEPLAG-MT")
st.write(
    "Um assistente virtual que responde com base em documentos oficiais e mostra de onde tirou "
    "cada informação."
)
acoes = st.columns(2)
with acoes[0]:
    st.page_link("paginas/publico_cadastro.py", label="Criar conta", icon=":material/person_add:")
with acoes[1]:
    st.page_link("paginas/publico_entrar.py", label="Entrar", icon=":material/login:")

faz, nao_faz = st.columns(2)
with faz, st.container(border=True):
    st.markdown("**O que o assistente faz**")
    st.markdown("  \n".join(f":material/check: {item}" for item in FAZ))
with nao_faz, st.container(border=True):
    st.markdown("**O que ele não faz**")
    st.markdown("  \n".join(f":material/close: {item}" for item in NAO_FAZ))

st.header("Serviços", divider=False)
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

st.header("Perguntas de exemplo", divider=False)
st.info(TEXTO_PERGUNTAS_PENDENTES, icon=":material/schedule:")

st.header("Sua privacidade", divider=False)
st.write(TEXTO_PRIVACIDADE)
links_documentos()
