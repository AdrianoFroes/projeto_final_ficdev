"""Termo de uso e política de privacidade: versões do cadastro e links (S01, S02, S07).

Pendências (fluxos §9 P4 e §10 L02, handoff #84): não há rota pública com a versão vigente nem
documento publicado com o texto. Enquanto isso, o cadastro envia as versões abaixo e a tela diz que
o texto está em preparação, sem inventar link.
"""

from __future__ import annotations

from typing import Literal

import streamlit as st
from cliente_api import AceiteTermos

from componentes.texto import escapar_markdown

TipoDocumento = Literal["termo_uso", "politica_privacidade"]

# TODO(#84): L02 — trocar por GET /v1/termos/vigentes quando a rota existir.
VERSOES_ACEITE_CADASTRO: AceiteTermos = {"termo_uso_versao": "1.0", "politica_privacidade_versao": "1.0"}
# TODO(#84): P4 — URL do texto publicado de cada documento (vazio = ainda não publicado).
URLS_DOCUMENTOS: dict[str, str] = {}

NOMES: dict[str, str] = {"termo_uso": "Termo de uso", "politica_privacidade": "Política de privacidade"}
_LEITURA: dict[str, str] = {
    "termo_uso": "Ler o termo de uso",
    "politica_privacidade": "Ler a política de privacidade",
}
TEXTO_PENDENTE = (
    "O texto do Termo de uso e da Política de privacidade deste protótipo ainda está em preparação. "
    "Quando for publicado, o link aparece aqui."
)


def links_documentos(tipos: tuple[str, ...] = ("termo_uso", "politica_privacidade")) -> None:
    """Um botão de link por documento publicado, com "(abre em outra aba)" (AC-22).

    Documento sem URL publicada: uma frase só, dizendo que o texto está em preparação.
    """
    pendente = False
    for tipo in tipos:
        url = URLS_DOCUMENTOS.get(tipo)
        if url:
            st.link_button(f"{_LEITURA[tipo]} (abre em outra aba)", url, icon=":material/open_in_new:")
        else:
            pendente = True
    if pendente:
        st.caption(f":material/info: {TEXTO_PENDENTE}")


def rotulo_aceite(tipo: str, versao: str) -> str:
    """Rótulo da caixa de aceite da S07. A versão vem da API: entra escapada."""
    artigo = "o" if tipo == "termo_uso" else "a"
    return f"Li e aceito {artigo} {NOMES[tipo].lower()}, versão {escapar_markdown(versao)}."
