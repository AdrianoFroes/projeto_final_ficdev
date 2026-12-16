"""Processamento de uma solicitação pela IA (RF03, RF10): extração estruturada de campos com
origem, classificação SEP01–SEP10 com confiança, pendências e o ``DicionarioResposta`` v1 com a
minuta individual. Quem aprova é sempre o revisor humano (ADR-003). Veja ``docs/ia/dicionario.md``.
"""

from seplag_ia.ia.solicitacao.campos import FonteTexto, extrair_campos, fontes_de
from seplag_ia.ia.solicitacao.classificacao import Classificacao, classificar, classificar_por_palavras
from seplag_ia.ia.solicitacao.dicionario import (
    EntradaDicionario,
    ResultadoDicionario,
    consulta_de_fontes,
    gerar_dicionario,
)

__all__ = [
    "Classificacao",
    "EntradaDicionario",
    "FonteTexto",
    "ResultadoDicionario",
    "classificar",
    "classificar_por_palavras",
    "consulta_de_fontes",
    "extrair_campos",
    "fontes_de",
    "gerar_dicionario",
]
