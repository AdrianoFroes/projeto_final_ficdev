"""Blocos reutilizáveis do protótipo aprovado (#124): destaque, grade, cartão de serviço e painel.

Cada função devolve um `st.container` com chave; o visual vem só do CSS (`web/estilo/portal.css`),
pela classe `.st-key-<chave>` que o Streamlit cria. As páginas montam peças, sem CSS próprio.
"""

from __future__ import annotations

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

# Ícone (Material Symbols) de cada serviço do catálogo, no espírito dos ícones de linha do protótipo.
ICONE_SERVICO: dict[str, str] = {
    "SEP01": "assignment",  # Concursos
    "SEP02": "work",  # Posse
    "SEP03": "payments",  # Remuneração
    "SEP04": "receipt_long",  # Holerite
    "SEP05": "bar_chart",  # Rendimentos
    "SEP06": "trending_up",  # Progressão
    "SEP07": "calendar_month",  # Licenças
    "SEP08": "credit_card",  # Consignação
    "SEP09": "person",  # Cadastro
    "SEP10": "schedule",  # Andamento
}
ICONE_PADRAO = "description"


def icone_servico(codigo: str) -> str:
    """Ícone do serviço no formato do Streamlit (`:material/nome:`); serviço novo usa o padrão."""
    return f":material/{ICONE_SERVICO.get(codigo, ICONE_PADRAO)}:"


def destaque() -> DeltaGenerator:
    """Abertura da página: título azul, frase de apoio e ações (protótipo: `.hero`)."""
    return st.container(key="sx_destaque")


def acoes_destaque() -> DeltaGenerator:
    """Linha de ações do destaque (botão principal e botão claro)."""
    return st.container(key="sx_acoes_destaque", horizontal=True)


def grade(nome: str) -> DeltaGenerator:
    """Grade responsiva de cartões (protótipo: `.services`, colunas automáticas)."""
    return st.container(key=f"sx_grade_{nome}")


def cartao(nome: str) -> DeltaGenerator:
    """Cartão de serviço (protótipo: `.tile`). `nome` deve ser único na página."""
    return st.container(key=f"sx_tile_{nome}")


def painel(nome: str) -> DeltaGenerator:
    """Painel branco com borda clara (protótipo: `.panel`). `nome` deve ser único na página."""
    return st.container(key=f"sx_painel_{nome}")
