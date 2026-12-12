"""Valida a estrutura do workflow de CI (#6) como texto, sem executá-lo e sem PyYAML."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CI = RAIZ / ".github" / "workflows" / "ci.yml"


def _texto() -> str:
    return CI.read_text(encoding="utf-8")


def test_ci_dispara_em_pull_request_para_develop_e_main():
    m = re.search(r"^on:\n(?:[ ]+.*\n)*?[ ]+pull_request:\n[ ]+branches:\s*\[([^\]]*)\]", _texto(), re.M)
    assert m, "gatilho pull_request com branches não encontrado"
    assert {b.strip() for b in m.group(1).split(",")} == {"develop", "main"}


def test_ci_tem_job_chamado_ci():
    assert re.search(r"^jobs:\n(?:[ ]+.*\n|\n)*?[ ]{2}ci:\s*$", _texto(), re.M)


def test_ci_tem_permissao_minima_de_leitura():
    assert re.search(r"^permissions:\n[ ]+contents: read\s*$", _texto(), re.M)


def test_ci_executa_verificacoes_na_ordem_esperada():
    texto = _texto()
    ordem = [
        "verificar_segredos.py",
        "ruff check",
        "ruff format --check",
        "validar_contratos.py",
        "pytest",
    ]
    posicoes = []
    for item in ordem:
        idx = texto.find(item, texto.index("steps:"))
        assert idx != -1, f"passo ausente: {item}"
        posicoes.append(idx)
    assert posicoes == sorted(posicoes)


def test_readme_tem_badge_do_ci():
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "actions/workflows/ci.yml/badge.svg" in readme
