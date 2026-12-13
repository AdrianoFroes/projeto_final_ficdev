"""Marca (#121): logo SEPLAG + Governo de MT sempre com a faixa de protótipo, cores do manual."""

from pathlib import Path

import pytest
from componentes.marca import (
    CAMINHO_LOGO,
    LARGURA_LOGO_PX,
    LARGURA_MINIMA_MANUAL_PX,
    TEXTO_ALT_LOGO,
    html_faixa_prototipo,
    html_logo,
)
from componentes.visual import TEXTO_AVISO_PROTOTIPO
from estilo.css import montar_css
from estilo.preferencias import PreferenciasAcessibilidade
from estilo.tokens import FONTE, NORMAL
from streamlit.testing.v1 import AppTest

INICIO = str(Path(__file__).resolve().parents[3] / "web" / "Inicio.py")


def test_logo_existe_e_e_png():
    assert CAMINHO_LOGO.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_logo_tem_texto_alternativo_e_nao_distorce():
    html = html_logo()
    assert 'alt="SEPLAG' in html and "Governo de Mato Grosso" in TEXTO_ALT_LOGO
    assert f'width="{LARGURA_LOGO_PX}"' in html and "height:auto" in html
    assert "data:image/png;base64," in html  # sem pedido a servidor externo
    assert LARGURA_LOGO_PX >= LARGURA_MINIMA_MANUAL_PX


def test_faixa_tem_texto_do_aviso_e_papel_de_nota():
    html = html_faixa_prototipo()
    assert 'role="note"' in html
    assert "não é canal oficial" in TEXTO_AVISO_PROTOTIPO
    assert TEXTO_AVISO_PROTOTIPO in html


def test_primaria_e_o_azul_do_manual():
    assert NORMAL["primaria"] == "#232C77"
    assert FONTE.startswith("Calibri")


def test_css_tem_marca_e_faixa_nas_duas_camadas():
    css = montar_css(PreferenciasAcessibilidade(alto_contraste=True))
    assert css.count(".sx-faixa-prototipo") >= 2
    assert css.count(".sx-marca") >= 2
    assert "--sx-fonte:Calibri" in css


@pytest.fixture
def _mock(monkeypatch):
    monkeypatch.setenv("MOCK", "1")
    monkeypatch.setenv("AMBIENTE", "desenvolvimento")


def _htmls(bloco) -> list[str]:
    return [e.proto.body for e in bloco.get("html")]


def test_app_mostra_logo_com_faixa_na_barra_e_faixa_no_topo(_mock):
    at = AppTest.from_file(INICIO, default_timeout=10).run()
    assert not at.exception
    barra = _htmls(at.sidebar)
    assert 'class="sx-marca"' in barra[0]
    assert "sx-faixa-prototipo" in barra[1]  # a logo nunca aparece sem o aviso logo abaixo
    assert any("sx-faixa-prototipo" in h for h in _htmls(at.main))


def test_logo_fica_sobre_branco_no_alto_contraste():
    css = montar_css(PreferenciasAcessibilidade(alto_contraste=True))
    camada = css[css.rindex(".sx-marca") :]
    assert "background: #ffffff !important" in camada


def test_s07_aceite_pendente_mantem_logo_e_faixa(_mock):
    from cliente_api import ClienteMock

    at = AppTest.from_file(INICIO, default_timeout=10)
    tokens = ClienteMock.entrar_como("solicitante")
    usuario = ClienteMock(tokens).auth_eu()
    usuario["aceites_pendentes"] = [{"tipo": "termo_uso", "versao_vigente": "1.1"}]
    at.session_state["sessao_tokens"] = tokens
    at.session_state["sessao_usuario"] = usuario
    at.run()
    assert not at.exception
    barra = _htmls(at.sidebar)
    assert 'class="sx-marca"' in barra[0] and "sx-faixa-prototipo" in barra[1]
