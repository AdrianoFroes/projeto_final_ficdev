"""Valida a estrutura do workflow de CI (#6) sem executá-lo."""

from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
CI = RAIZ / ".github" / "workflows" / "ci.yml"


def _carregar() -> dict:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def test_ci_dispara_em_pull_request_para_develop_e_main():
    gatilhos = _carregar()[True]  # PyYAML interpreta a chave `on` como True
    assert set(gatilhos["pull_request"]["branches"]) == {"develop", "main"}


def test_ci_tem_job_chamado_ci_com_permissao_minima():
    wf = _carregar()
    assert "ci" in wf["jobs"]
    assert wf["permissions"] == {"contents": "read"}


def test_ci_executa_verificacoes_na_ordem_esperada():
    passos = " ".join(p.get("run", "") for p in _carregar()["jobs"]["ci"]["steps"])
    ordem = [
        "verificar_segredos.py",
        "ruff check",
        "ruff format --check",
        "validar_contratos.py",
        "pytest",
    ]
    posicoes = [passos.index(item) for item in ordem]
    assert posicoes == sorted(posicoes)


def test_readme_tem_badge_do_ci():
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "workflows/ci.yml" in readme
