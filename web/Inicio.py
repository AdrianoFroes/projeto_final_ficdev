"""Ponto de entrada da web do Assistente SEPLAG-MT (Streamlit). Rode: `MOCK=1 streamlit run web/Inicio.py`.

Sem `st.set_page_config(page_title=...)`: o título da aba vem de cada `st.Page`
("‹página› — Assistente SEPLAG-MT"), único por página (WCAG 2.4.2).

Fluxo de cada execução:
1. preferências de acessibilidade (sessão ou URL) e CSS do design system;
2. `st.navigation` com TODAS as páginas (escondido, `position="hidden"`), para que uma página sem
   permissão aberta por link mostre o estado "sem permissão" em vez de sumir;
3. barra lateral na ordem D5, com o menu montado pelas permissões de `GET /v1/auth/eu` (D1);
4. faixa de protótipo no topo da área principal (#121);
5. a página escolhida, ou o estado de bloqueio (sem permissão, precisa entrar, já conectado);
   com aceite de termos pendente, a única página é Entrar, que mostra a S07 (fluxos §3.2);
6. aviso de protótipo como último bloco da área principal.
"""

from __future__ import annotations

import streamlit as st
from componentes import sessao
from componentes.acessibilidade import sincronizar_preferencias
from componentes.layout import barra_lateral, mostrar_bloqueio, mostrar_mensagem_topo
from componentes.marca import faixa_prototipo, rodape
from componentes.navegacao import ENTRAR, PAGINAS, acesso, pagina_inicial
from componentes.visual import aplicar_estilo, aviso_prototipo

prefs = sincronizar_preferencias(st.query_params, st.session_state)
aplicar_estilo(prefs)  # mesmas escolhas que acabaram de ser regravadas em st.query_params

usuario = sessao.usuario()
permissoes = sessao.permissoes()
inicial = pagina_inicial(permissoes)
paginas = {
    definicao.arquivo: st.Page(
        definicao.arquivo,
        title=definicao.titulo_aba,
        icon=definicao.icone,
        url_path=definicao.url_path,
        default=definicao is inicial,
    )
    for definicao in PAGINAS
}
atual = st.navigation(list(paginas.values()), position="hidden")

if sessao.consumir_ir_inicio():
    st.switch_page(paginas[inicial.arquivo])

definicao_atual = next(d for d in PAGINAS if paginas[d.arquivo] is atual)

aceite_pendente = bool(sessao.aceites_pendentes())
if aceite_pendente and definicao_atual is not ENTRAR:
    st.switch_page(paginas[ENTRAR.arquivo])  # S07 é o único destino até o aceite

barra_lateral(paginas, usuario, prefs)
faixa_prototipo()
mostrar_mensagem_topo()

situacao = "permitido" if aceite_pendente else acesso(definicao_atual, permissoes)
if situacao == "permitido":
    atual.run()
else:
    mostrar_bloqueio(situacao, definicao_atual, paginas, inicial.arquivo)

rodape()
aviso_prototipo()
