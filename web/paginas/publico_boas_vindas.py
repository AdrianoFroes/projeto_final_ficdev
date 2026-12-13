"""S01 Boas-vindas. Pública. Placeholder do esqueleto (#20); a tela é da issue #65.

Já mostra os estados carregando, vazio e erro do catálogo (`GET /v1/servicos`, fluxos §8).
"""

import streamlit as st
from cliente_api import ErroApi
from componentes import sessao
from componentes.layout import mostrar_erro, pagina_em_construcao

pagina_em_construcao(
    "Boas-vindas",
    "Tire dúvidas sobre os serviços da SEPLAG-MT e acompanhe seus pedidos.",
    issue=65,
)

st.subheader("Assuntos que o assistente conhece")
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
    else:
        # Nome vem da API: st.text (sem interpretar Markdown), nunca st.markdown (web/README).
        for servico in cartoes:
            st.text(f"• {servico['nome']}")
