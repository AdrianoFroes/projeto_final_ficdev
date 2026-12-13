"""Blocos do protótipo aprovado (#124) e S01 montada com eles."""

from pathlib import Path

import pytest
from cliente_api import ClienteMock
from componentes.portal import ICONE_PADRAO, ICONE_SERVICO, icone_servico
from estilo.css import montar_css
from streamlit.testing.v1 import AppTest

INICIO = str(Path(__file__).resolve().parents[3] / "web" / "Inicio.py")


@pytest.fixture
def _mock(monkeypatch):
    monkeypatch.setenv("MOCK", "1")
    monkeypatch.setenv("AMBIENTE", "desenvolvimento")


def test_todo_servico_do_catalogo_tem_icone():
    codigos = {s["codigo"] for s in ClienteMock().listar_servicos()} - {"GERAL"}
    assert codigos <= set(ICONE_SERVICO)
    assert icone_servico("SEP04") == ":material/receipt_long:"
    assert icone_servico("NOVO") == f":material/{ICONE_PADRAO}:"


def test_css_tem_grade_cartao_painel_e_destaque():
    css = montar_css()
    for seletor in (
        '[class*="st-key-sx_grade_"]',
        '[class*="st-key-sx_tile_"]',
        '[class*="st-key-sx_painel_"]',
    ):
        assert seletor in css
    assert ".st-key-sx_destaque" in css and "repeat(auto-fill, minmax(10rem, 1fr))" in css


def test_s01_tem_um_cartao_por_servico_e_painel_de_ajuda(_mock):
    at = AppTest.from_file(INICIO, default_timeout=10).run()
    assert not at.exception
    servicos = [s for s in ClienteMock().listar_servicos() if s["codigo"] != "GERAL"]
    acoes = [b for b in at.main.button if b.key and b.key.startswith("bv_perguntar_")]
    assert len(acoes) == len(servicos)
    assert at.button(key="bv_assistente").label == "Acessar assistente virtual"
    at.button(key="bv_assistente").click().run()
    assert [t.value for t in at.title] == ["Entrar"]
