"""Resumo em texto de um gráfico (AC-20, RNF-UX-01). Regras fixas, sem LLM. Python puro."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

Serie = Mapping[str, float | None] | Sequence[tuple[str, float | None]]


def formatar_numero(valor: float) -> str:
    """Número no padrão brasileiro: milhar com ponto e decimal com vírgula (até 2 casas)."""
    if abs(valor - round(valor)) < 1e-9:
        return f"{round(valor):,}".replace(",", ".")
    texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return texto.rstrip("0").rstrip(",")


def _com_unidade(valor: float, unidade: str) -> str:
    numero = formatar_numero(valor)
    if not unidade:
        return numero
    return f"{numero}{unidade}" if unidade.startswith("%") else f"{numero} {unidade}"


def resumo_texto(serie: Serie, titulo: str = "", unidade: str = "") -> str:
    """Resume uma série em frases curtas para quem não enxerga o gráfico.

    Entrada: pontos `(rótulo, valor)` na ordem do eixo (ou dicionário), `titulo` opcional e
    `unidade` opcional ("%", "solicitações"). Valor `None` conta como "sem dado".
    Saída: texto com a quantidade de pontos, maior e menor valor (primeira ocorrência em empate) e
    a variação do primeiro ao último ponto. Sem dados: "Não há dados para mostrar."
    """
    pontos = list(serie.items()) if isinstance(serie, Mapping) else list(serie)
    validos = [(rotulo, valor) for rotulo, valor in pontos if valor is not None]
    prefixo = f"{titulo.strip()}: " if titulo.strip() else ""
    if not validos:
        return f"{prefixo}Não há dados para mostrar."

    frases = []
    if len(validos) == 1:
        rotulo, valor = validos[0]
        frases.append(f"Um ponto: {rotulo} com {_com_unidade(valor, unidade)}.")
    else:
        primeiro, ultimo = validos[0], validos[-1]
        maior = max(validos, key=lambda p: p[1])
        menor = min(validos, key=lambda p: p[1])
        frases.append(f"{len(validos)} pontos, de {primeiro[0]} a {ultimo[0]}.")
        frases.append(f"Maior valor: {_com_unidade(maior[1], unidade)} em {maior[0]}.")
        frases.append(f"Menor valor: {_com_unidade(menor[1], unidade)} em {menor[0]}.")
        ini, fim = primeiro[1], ultimo[1]
        if fim == ini:
            frases.append(f"Do primeiro ao último ponto, o valor ficou igual a {_com_unidade(ini, unidade)}.")
        else:
            verbo = "subiu" if fim > ini else "caiu"
            variacao = ""
            if ini != 0:
                pct = abs(fim - ini) / abs(ini) * 100
                variacao = f" ({formatar_numero(round(pct, 1))}%)"
            frases.append(
                f"Do primeiro ao último ponto, o valor {verbo} de {_com_unidade(ini, unidade)} "
                f"para {_com_unidade(fim, unidade)}{variacao}."
            )
    ausentes = len(pontos) - len(validos)
    if ausentes:
        frases.append(f"{ausentes} {'ponto' if ausentes == 1 else 'pontos'} sem dado.")
    return prefixo + " ".join(frases)
