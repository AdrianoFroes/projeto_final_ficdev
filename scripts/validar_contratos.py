"""Valida que os contratos (JSON Schemas e JSONs de config) são JSON válidos e,
se houver lotes do acervo em data/acervo/gemini, valida-os contra o schema."""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def main() -> int:
    falhas = 0
    for p in [*RAIZ.glob("contracts/schemas/*.json"), *RAIZ.glob("config/dominio/*.json")]:
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            print(f"ERRO {p.relative_to(RAIZ)}: {e}")
            falhas += 1
    lotes = sorted(RAIZ.glob("data/acervo/gemini/*.json"))
    if lotes:
        import jsonschema

        schema = json.loads((RAIZ / "contracts/schemas/acervo_gemini.v1.json").read_text(encoding="utf-8"))
        validador = jsonschema.Draft202012Validator(schema)
        for p in lotes:
            dados = json.loads(p.read_text(encoding="utf-8"))
            erros = sorted(validador.iter_errors(dados), key=lambda e: list(e.path))
            for e in erros[:20]:
                print(f"ERRO {p.name} {'/'.join(map(str, e.path))}: {e.message}")
            falhas += len(erros)
    print("contratos ok" if not falhas else f"{falhas} erro(s)")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
