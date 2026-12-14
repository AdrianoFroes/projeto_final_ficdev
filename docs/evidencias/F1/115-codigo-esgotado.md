# Evidências: #115, contrato 1.5.0 com o `type` próprio para o código esgotado

**Branch:** `feat/nucleo/115-codigo-esgotado` · **Agente:** nucleo-arquiteta · **Data:** 13/12/2026

Origem: o handoff L22 da Experiência (#65, telas S03, S05 e S06). No contrato 1.4.1, o 401 das três operações com código de 6 dígitos não separava "código errado" de "desafio esgotado ou vencido". Por isso a web contava as tentativas sozinha, e o contador se perdia num F5. A líder escolheu a **opção A**: um `type` próprio, `.../codigo-esgotado`.

## Decisão de status: continua 401

| Opção | Efeito em quem já trata 401 (web da #65/#119) | Decisão |
|---|---|---|
| **401 com `type` próprio** | Nada muda para quem trata pelo status: a tela mostra a mensagem do 401, como hoje. Quem lê o `type` mostra "peça um novo código" | **Escolhida** |
| 410 Gone | Status que a operação não documentava. A web cairia no tratamento genérico ("erro inesperado"), pior que hoje | Recusada |
| 422 | Já significa "campo inválido" (`validacao`, com `erros[]`). Misturaria dois casos no mesmo status, e a web mostraria erro de campo sem `erros` | Recusada |

Assim, o corpo continua no schema `Problema`, os cabeçalhos são os mesmos (`WWW-Authenticate`, `X-Correlation-ID`) e a lista de status das três operações não muda. A regra entrou no cabeçalho do contrato: um `type` novo num status que a operação já documenta é mudança compatível e sobe o MINOR. A descrição de `Problema.type` passou a dizer que a lista é aberta e que o cliente que não conhece o `type` trata pelo `status`.

## Regra (igual nas três operações)

| Situação do desafio | Resposta |
|---|---|
| Código certo, dentro de 10 min e com tentativa sobrando | Sucesso (204 ou 200) |
| Código errado, 1ª a 4ª tentativa | 401 `.../nao-autenticado` |
| Código errado na **5ª** tentativa | 401 `.../codigo-esgotado` (já avisa que acabou) |
| Qualquer código depois de 5 tentativas, ou depois de 10 min | 401 `.../codigo-esgotado` |
| Desafio desconhecido, de outra finalidade (mesmo vencido) ou já usado | 401 `.../nao-autenticado` |

Saída do esgotado:

- **Esgotado por tentativas, ainda nos 10 min:** `POST /v1/auth/codigo/reenvio` manda outro código e zera as tentativas.
- **Vencido:** o reenvio **não** renova, regra que já valia desde a #26 (`rotacionar_codigo` recusa o desafio vencido). A pessoa recomeça a etapa: na confirmação de e-mail, refaz o cadastro com o mesmo e-mail, e a conta pendente recebe um código novo; no 2FA, faz o login de novo; na recuperação, faz um novo pedido. A web distingue os dois casos pelo `expira_em` do `DesafioCodigo`.

## Sem revelar se a conta existe

Antes, o cadastro com CPF ou e-mail já cadastrado devolvia um `desafio_id` que não era gravado. Na 1.4.1 isso não importava, porque todo erro era o mesmo 401. Com dois `type`, um desafio inexistente daria sempre `nao-autenticado` e nunca `codigo-esgotado`. Seria a "terceira forma" que denuncia a conta.

Correção: `ServicoAutenticacao._emitir_desafio_ficticio` grava o desafio fictício como um desafio comum, com `usuario_id=None` e `codigo_hmac = HMAC_NUNCA_CONFERE` (vazio, que nenhum código confere). A comparação em tempo constante continua rodando. O fictício conta tentativas, vence, é renovado no reenvio (sem enviar e-mail e continuando a nunca conferir) e esgota exatamente como o real. Ninguém consegue confirmá-lo: mesmo que o código conferisse, `confirmar_email` recusa o desafio sem destinatário antes de ativar qualquer conta (`test_115_ficticio_mesmo_se_o_codigo_conferisse_nao_ativa_nada`).

O teste `test_nenhuma_resposta_revela_se_a_conta_existe` roda a mesma sequência num desafio fictício (CPF já cadastrado) e num real (conta nova): 6 códigos errados, reenvio, 1 errado e o vencido. Ele compara status, corpo inteiro (menos o `correlation_id`) e cabeçalhos. As duas sequências são iguais: `nao-autenticado` ×4, `codigo-esgotado` ×2, 202, `nao-autenticado` e `codigo-esgotado`.

## O que foi implementado e o que ficou só no contrato

| Operação | Situação na API | Nesta issue |
|---|---|---|
| `auth_confirmar_email` | Implementada (#26) | **Implementado:** `CodigoEsgotado` no domínio, desafio fictício gravado e testes de domínio e de API |
| `auth_verificar_2fa` | Não existe (F3, #36) | Só contrato. O `_validar_codigo` já levanta `CodigoEsgotado`, então a #36 herda a regra ao reutilizá-lo |
| `auth_redefinir_senha` | Não existe (F3, #36) | Só contrato. A #36 deve emitir o desafio de conta inexistente com `_emitir_desafio_ficticio("recuperacao_senha")` |

## O que mudou, por arquivo

| Arquivo | Mudança |
|---|---|
| `contracts/openapi.yaml` | 1.5.0; regra do `type` novo no cabeçalho; item 12 em `info.description`; resposta `NaoAutenticadoCodigo` com os exemplos `codigo_incorreto` e `codigo_esgotado`; schema `ProblemaCodigoEsgotado` (`allOf` `Problema` com `type`, `title` e `status: 401` fixos); descrição nas 3 operações e o 401 delas apontando para `NaoAutenticadoCodigo` |
| `src/seplag_ia/core/erros.py` | `CodigoEsgotado(NaoAutenticado)`: `tipo = "codigo-esgotado"`, 401 com `WWW-Authenticate` |
| `src/seplag_ia/dominio/autenticacao.py` | `MSG_CODIGO_ESGOTADO`, `HMAC_NUNCA_CONFERE`, `Desafio.usuario_id: str \| None`, `_emitir_desafio_ficticio`, `_recusar_desafio_fechado` (escolhe o `type` quando `reservar_tentativa` recusa; não concede tentativa), 5ª errada → `CodigoEsgotado` e reenvio do fictício sem código válido |
| `src/seplag_ia/api/auth.py` | Docstring de `auth_confirmar_email` |
| `tests/unit/test_contrato_1_5_0.py` | 17 testes: contrato das 3 operações, exemplos contra o domínio, API com `TestClient` e o teste de enumeração |
| `tests/unit/test_dominio_autenticacao.py` | 10 testes novos (`test_115_*`) e 3 ajustados: o duplicado agora grava o fictício (2) e o vencido tem `type` próprio (1) |

## Comparação automática 1.4.1 → 1.5.0

Script de comparação fora do repositório, o mesmo método da #110. Ele confere operações (`operationId`, rota, `x-permissao`, respostas), schemas, propriedades, `required`, tipos, enums e restrições. Quando a referência de uma resposta muda, confere também o schema do corpo e os cabeçalhos. Base: `contracts/openapi.yaml` de `origin/develop` (`104ce6d`, 1.4.1).

```
versão: 1.4.1 -> 1.5.0
rotas: 77 -> 77; operações: 92 -> 92
schemas: 97 -> 98; respostas: 10 -> 11

MUDANÇAS (aditivas ou documentação):
  +   ok auth_confirmar_email 401: mesmo schema [{'$ref': '#/components/schemas/Problema'}] e cabeçalhos ['WWW-Authenticate', 'X-Correlation-ID']
  +   ok auth_redefinir_senha 401: mesmo schema [{'$ref': '#/components/schemas/Problema'}] e cabeçalhos ['WWW-Authenticate', 'X-Correlation-ID']
  +   ok auth_verificar_2fa 401: mesmo schema [{'$ref': '#/components/schemas/Problema'}] e cabeçalhos ['WWW-Authenticate', 'X-Correlation-ID']
  + descrição (documentação): auth_confirmar_email
  + descrição (documentação): auth_redefinir_senha
  + descrição (documentação): auth_verificar_2fa
  + resposta (componente) nova: NaoAutenticadoCodigo
  + resposta 401 de auth_confirmar_email: #/components/responses/NaoAutenticado -> #/components/responses/NaoAutenticadoCodigo (conferir abaixo)
  + resposta 401 de auth_redefinir_senha: #/components/responses/NaoAutenticado -> #/components/responses/NaoAutenticadoCodigo (conferir abaixo)
  + resposta 401 de auth_verificar_2fa: #/components/responses/NaoAutenticado -> #/components/responses/NaoAutenticadoCodigo (conferir abaixo)
  + schema novo: ProblemaCodigoEsgotado

INCOMPATIBILIDADES: nenhuma
```

## Verificações (DoD)

Rodadas no worktree com `PYTHONPATH=<worktree>/src`:

| Comando | Resultado |
|---|---|
| `ruff check .` | All checks passed |
| `ruff format --check .` | 164 arquivos já formatados |
| `python scripts/validar_contratos.py` | contratos ok |
| `python scripts/verificar_segredos.py --todos` | ok: 195 arquivos sem segredos |
| `pytest -q --cov` | 1709 passaram e 17 foram pulados (banco e seed do PR #86); cobertura total de 99,77%; `core/erros.py` 100%; `dominio/autenticacao.py` 99% (a linha sem cobertura já era assim antes) |

## Consumidores

- **Squad Experiência:** #119, mais a web da #65 (telas S03, S05 e S06). Pode trocar o contador local pelo `type`. Com `.../codigo-esgotado`: se ainda está nos 10 min (`expira_em`), oferecer "pedir novo código"; se venceu, levar ao recomeço da etapa (cadastro de novo, login ou novo pedido de recuperação). Com `.../nao-autenticado`: "código incorreto, tente de novo". O MOCK de `web/cliente_api.py` deve imitar a regra: a 5ª errada já responde `codigo-esgotado`. Nada quebra se a web continuar tratando só o 401.

## Pendências e riscos

- **Handoff para Dados (PR #86, `app.otp`):** `usuario_id` está `NOT NULL REFERENCES app.usuario`. Com o desafio fictício, a coluna precisa aceitar nulo, e o `ix_otp_usuario` continua valendo. Sem isso, o repositório Postgres não consegue gravar o fictício e volta a enumeração. Rascunho no relatório da issue.
- **#36 (2FA e recuperação):** reutilizar `_validar_codigo` (o `type` vem junto) e `_emitir_desafio_ficticio("recuperacao_senha")` para a conta inexistente. Repetir o teste de enumeração nas duas rotas.
- **Volume:** cada cadastro repetido grava agora uma linha, como um cadastro novo já gravava. O risco de inundação é o mesmo de antes e depende do limite de taxa por tabela (RNF-SEG-06), ainda pendente. A limpeza de desafios vencidos deve tratar os dois tipos da mesma forma.
