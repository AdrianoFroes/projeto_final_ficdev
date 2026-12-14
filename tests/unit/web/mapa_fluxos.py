"""Tabela esperada de páginas × perfis, copiada À MÃO de docs/ux/fluxos.md §3.2 e D4.

Não é gerada do código da web, para os testes pegarem qualquer divergência entre o registro de
páginas (`web/componentes/navegacao.py`) e o documento. Usada por `test_web_navegacao.py` e
`test_web_app_paginas.py`.
"""

from cliente_api import PERFIS, ClienteMock

# Seção → página → perfis que a veem (fluxos §3.2; o auditor vê a fila em modo leitura).
TODOS = set(PERFIS)
EQUIPE_FILA = {"atendente", "revisor", "gestor", "auditor", "admin"}
MAPA_FLUXOS: dict[str, dict[str, set[str]]] = {
    "Atendimento": {
        "Assistente": TODOS,
        "Minhas solicitações": TODOS,
        "Nova solicitação": TODOS,
    },
    "Equipe SEPLAG": {
        "Fila de solicitações": EQUIPE_FILA,
        "Painel de indicadores": EQUIPE_FILA,
        "Relatório gerencial": {"gestor"},
    },
    "Gestão": {
        "Acervo": {"curador_acervo", "admin"},
        "Auditoria": {"auditor", "admin"},
        "Administração": {"admin"},
    },
    "Conta": {
        "Notificações": TODOS,
        "Meus dados": TODOS,
    },
}

PAGINA_INICIAL_D4 = {
    "solicitante": "Assistente",
    "atendente": "Fila de solicitações",
    "revisor": "Fila de solicitações",
    "gestor": "Fila de solicitações",
    "curador_acervo": "Acervo",
    "auditor": "Fila de solicitações",
    "admin": "Fila de solicitações",
}


def menu_esperado(perfil: str) -> dict[str, list[str]]:
    """Menu do perfil segundo a tabela dos fluxos, na ordem do documento."""
    esperado: dict[str, list[str]] = {}
    for secao, paginas in MAPA_FLUXOS.items():
        visiveis = [titulo for titulo, perfis in paginas.items() if perfil in perfis]
        if visiveis:
            esperado[secao] = visiveis
    return esperado


def permissoes_do_mock(perfil: str) -> list[str]:
    return ClienteMock(ClienteMock.entrar_como(perfil)).auth_eu()["permissoes"]
