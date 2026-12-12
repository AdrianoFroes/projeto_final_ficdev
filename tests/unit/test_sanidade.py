import json
from pathlib import Path

import seplag_ia

RAIZ = Path(__file__).resolve().parents[2]


def test_pacote_tem_versao():
    assert seplag_ia.__version__


def test_contratos_json_sao_validos():
    for arquivo in (RAIZ / "contracts" / "schemas").glob("*.json"):
        json.loads(arquivo.read_text(encoding="utf-8"))
