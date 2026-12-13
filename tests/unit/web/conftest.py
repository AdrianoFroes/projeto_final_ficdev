"""Configuração dos testes da web (Squad Experiência).

A web roda com ``streamlit run web/Inicio.py``, que coloca a pasta ``web/`` no
``sys.path``; por isso os módulos são importados como ``componentes.*`` e
``estilo.*``. Aqui os testes imitam esse comportamento sem alterar o
``pyproject.toml`` (arquivo do Squad Núcleo).
"""

import sys
from pathlib import Path

PASTA_WEB = Path(__file__).resolve().parents[3] / "web"

if str(PASTA_WEB) not in sys.path:
    sys.path.insert(0, str(PASTA_WEB))
