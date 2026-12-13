"""Peças de tela comuns a S13–S17: nome do serviço, selo da situação e campo dinâmico do serviço.

O solicitante só vê a `SituacaoPublica` (ADR-006), com o rótulo de `componentes/situacao.py`
(ícone + palavra; a cor é só reforço). Texto vindo da API vai escapado.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

import streamlit as st
from cliente_api import CampoObrigatorio, ErroApi, Servico

from componentes import sessao
from componentes.formulario import rotulo_campo
from componentes.solicitacoes import ler_data
from componentes.texto import escapar_markdown
from componentes.visual import mostrar_situacao


def catalogo_ou_vazio() -> dict[str, Servico]:
    """Catálogo por código; se a API falhar, vazio (a tela mostra o código do serviço)."""
    try:
        return {s["codigo"]: s for s in sessao.catalogo_servicos()}
    except ErroApi:
        return {}


def nome_servico(catalogo: Mapping[str, Servico], codigo: str) -> str:
    """Nome do serviço do catálogo, já escapado (ou o próprio código, se o catálogo não o tiver)."""
    servico = catalogo.get(codigo)
    return escapar_markdown(servico["nome"] if servico else codigo)


def situacao_com_apoio(situacao: str, prazo: str | date | None = None) -> None:
    """Selo + frase de apoio (com "Envie até DD/MM/AAAA" em `aguardando_complementacao`)."""
    mostrar_situacao(situacao, "solicitante", ler_data(prazo))


def campo_servico(
    campo: CampoObrigatorio, chave: str, erro: str | None = None, *, opcional: bool = False
) -> Any:
    """Campo de `Servico.campos_obrigatorios` (wireframes S13): texto, data, número ou opção.

    O rótulo vem da API (escapado); o valor fica guardado como rascunho (AC-17).
    """
    rotulo = rotulo_campo(escapar_markdown(campo["rotulo"]), erro=erro, opcional=opcional)
    sessao.restaurar_rascunho(chave)
    tipo = campo["tipo"]
    if tipo == "data":
        valor = st.date_input(rotulo, value=None, format="DD/MM/YYYY", key=chave)
    elif tipo == "numero":
        valor = st.number_input(rotulo, value=None, key=chave)
    elif tipo == "opcao":
        opcoes = list(campo.get("opcoes") or [])
        valor = st.selectbox(rotulo, opcoes, index=None, placeholder="Escolha uma opção", key=chave)
    else:
        valor = st.text_input(rotulo, key=chave)
    sessao.guardar_rascunho(chave, valor)
    if erro:
        st.caption(f":material/error: Erro: {erro}")
    return valor


def valor_legivel(valor: Any) -> str:
    """Valor de campo para ler na revisão e no detalhe (data em DD/MM/AAAA), escapado."""
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, str):
        try:
            return date.fromisoformat(valor).strftime("%d/%m/%Y")
        except ValueError:
            return escapar_markdown(valor)
    return escapar_markdown(str(valor))
