"""Marca: logo SEPLAG + Governo de MT e faixa de protótipo (manual de marca do Governo de MT, #121).

Regras do manual aplicadas aqui:
- a logo nunca é distorcida nem recolorida (largura fixa, altura automática, sem filtro de cor);
- largura bem acima do mínimo do manual (57 px) e área de proteção em volta;
- fundo branco atrás da logo, também no alto contraste.

A logo vem SEMPRE acompanhada da faixa "Protótipo acadêmico — não é canal oficial": as telas pedem
CPF e senha, e o protótipo não pode ser confundido com um serviço oficial do Governo de MT.
A imagem é embutida em base64 (sem pedido a servidor externo) e tem texto alternativo (WCAG 1.1.1).
"""

from __future__ import annotations

import base64
import html
from functools import lru_cache
from pathlib import Path

import streamlit as st

from componentes.visual import TEXTO_AVISO_PROTOTIPO

CAMINHO_LOGO = Path(__file__).resolve().parents[1] / "estilo" / "marca" / "seplag-governo-mt.png"
TEXTO_ALT_LOGO = "SEPLAG — Secretaria de Estado de Planejamento e Gestão — Governo de Mato Grosso"
LARGURA_MINIMA_MANUAL_PX = 57
LARGURA_LOGO_PX = 220


@lru_cache(maxsize=1)
def _logo_base64() -> str:
    return base64.b64encode(CAMINHO_LOGO.read_bytes()).decode("ascii")


def html_logo() -> str:
    """HTML da logo com texto alternativo, largura fixa e altura automática (sem distorcer)."""
    return (
        '<div class="sx-marca">'
        f'<img src="data:image/png;base64,{_logo_base64()}" alt="{html.escape(TEXTO_ALT_LOGO)}" '
        f'width="{LARGURA_LOGO_PX}" style="height:auto">'
        "</div>"
    )


def html_faixa_prototipo() -> str:
    """HTML da faixa de protótipo: rótulo "Atenção:" + borda, nunca só cor (WCAG 1.4.1)."""
    return (
        '<div class="sx-faixa-prototipo" role="note">'
        f"<strong>Atenção:</strong> {html.escape(TEXTO_AVISO_PROTOTIPO)}"
        "</div>"
    )


def html_barra_gov() -> str:
    """Faixa institucional do topo: órgão à esquerda e selo de protótipo à direita (um só aviso)."""
    return (
        '<div class="sx-barra-gov" role="note">'
        '<div class="sx-barra-gov__orgao">Governo de Mato Grosso <span>· Secretaria de Estado de '
        "Planejamento e Gestão</span></div>"
        f"{html_faixa_prototipo()}"
        "</div>"
    )


def html_rodape() -> str:
    """Rodapé institucional: o que é o protótipo, dados fictícios e acessibilidade (sem links inventados)."""
    return (
        '<footer class="sx-rodape">'
        "<div><strong>Assistente Inteligente SEPLAG-MT</strong>"
        "<p>Protótipo acadêmico do curso FIC Dev IA. Não substitui os canais oficiais.</p></div>"
        "<div><strong>Informação com fonte</strong>"
        "<p>Toda resposta cita o documento de origem. Sem fonte, o assistente avisa.</p></div>"
        "<div><strong>Acessibilidade</strong>"
        "<p>Ajuste o tamanho do texto e o contraste no menu lateral.</p></div>"
        "<div><strong>Privacidade</strong>"
        "<p>Use só dados fictícios neste protótipo.</p></div>"
        "</footer>"
    )


def logo_com_aviso() -> None:
    """Logo seguida da faixa de protótipo. Use no topo da barra lateral; nunca mostre só a logo."""
    st.html(html_logo())
    st.html(html_faixa_prototipo())


def faixa_prototipo() -> None:
    """Faixa institucional com o selo de protótipo, no topo da área principal de todas as telas."""
    st.html(html_barra_gov())


def rodape() -> None:
    """Rodapé institucional, no fim da área principal de todas as telas."""
    st.html(html_rodape())
