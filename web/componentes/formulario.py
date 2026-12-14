"""Rótulos de campo e resumo de erros de formulário (AC-05, AC-21). Python puro."""

from __future__ import annotations

from collections.abc import Sequence


def rotulo_campo(
    texto: str, erro: str | None = None, opcional: bool = False, ajuda: str | None = None
) -> str:
    """Monta o rótulo de um campo com ajuda, marca de opcional e erro dentro do próprio rótulo.

    O leitor de tela lê o rótulo ao chegar no campo; por isso o erro e a ajuda ficam nele e não só
    em `help=` ou em texto separado. Ordem: texto, (ajuda), (opcional), — erro: mensagem.
    Ex.: `rotulo_campo("CPF", erro="este CPF não é válido", ajuda="só números")`
    -> "CPF (só números) — erro: este CPF não é válido". `ValueError` se `texto` for vazio.
    """
    base = texto.strip()
    if not base:
        raise ValueError("O rótulo do campo não pode ser vazio.")
    if ajuda and ajuda.strip():
        base += f" ({ajuda.strip()})"
    if opcional:
        base += " (opcional)"
    if erro and erro.strip():
        base += f" — erro: {erro.strip()}"
    return base


def resumo_erros(erros: Sequence[str]) -> str:
    """Frase de resumo de erros para mostrar ANTES do formulário. Vazio se não houver erro.

    `erros` são os nomes dos campos com problema, na ordem do formulário (repetidos contam uma vez).
    Ex.: ["CPF", "Senha"] -> "Confira 2 campos: CPF, Senha."
    """
    campos = list(dict.fromkeys(e.strip() for e in erros if e and e.strip()))
    if not campos:
        return ""
    palavra = "campo" if len(campos) == 1 else "campos"
    return f"Confira {len(campos)} {palavra}: {', '.join(campos)}."
