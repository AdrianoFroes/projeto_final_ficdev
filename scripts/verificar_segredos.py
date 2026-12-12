"""Barra segredos no repositório (pre-commit e CI).

Uso: python scripts/verificar_segredos.py [--todos] [arquivos...]
Sem argumentos: verifica os arquivos em stage. --todos: todos os arquivos versionados.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PADROES = {
    "chave OpenAI": re.compile(r"sk-(?:proj-)?[A-Za-z0-9_\-]{32,}"),
    "chave AWS": re.compile(r"AKIA[0-9A-Z]{16}"),
    "chave privada": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "token GitHub": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "URL de banco com senha": re.compile(
        r"postgres(?:ql)?(?:\+\w+)?://[^:\s/]+:(?!seplag@|senha@|SENHA@|\$\{)[^@\s]{6,}@(?!localhost|127\.0\.0\.1|db[:/])"
    ),
}
PROIBIDOS = {".env", "whatsapp.local.json", "perfil.local.json", "secrets.toml"}
IGNORAR = {"scripts/verificar_segredos.py"}


def arquivos(todos: bool, args: list[str]) -> list[str]:
    if args:
        return args
    cmd = ["git", "ls-files"] if todos else ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"]
    saida = subprocess.run(cmd, capture_output=True, text=True).stdout
    return [linha for linha in saida.splitlines() if linha]


def main(argv: list[str]) -> int:
    todos = "--todos" in argv
    lista = arquivos(todos, [a for a in argv[1:] if a != "--todos"])
    erros = []
    for nome in lista:
        p = Path(nome)
        if p.name in PROIBIDOS:
            erros.append(f"{nome}: arquivo que nunca deve ser versionado")
            continue
        if nome in IGNORAR or not p.is_file() or p.stat().st_size > 2_000_000:
            continue
        try:
            texto = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for rotulo, rx in PADROES.items():
            for m in rx.finditer(texto):
                linha = texto.count("\n", 0, m.start()) + 1
                erros.append(f"{nome}:{linha}: possível {rotulo}")
    if erros:
        print("SEGREDOS ENCONTRADOS — commit bloqueado:\n" + "\n".join(erros))
        return 1
    print(f"ok: {len(lista)} arquivo(s) sem segredos")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
