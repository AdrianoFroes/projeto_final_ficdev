# Squad Dados — Leandro

> Playbook do squad. Lido pelo Claude líder de Leandro e por todos os subagentes `dados-*`.
> Regras gerais: `CLAUDE.md`. Requisitos: `docs/01-requisitos-e-regras.md`. Arquitetura: `docs/02-arquitetura-e-fluxogramas.md`. Git: `docs/03-git-e-coordenacao.md`.

## Missão
Banco de dados e engenharia de dados: modelo físico (schemas app, rag, bronze, silver, gold, audit), migrações, ingestão e verificação do acervo pesquisado pelo Gemini, regras de negócio e catálogo de serviços com fontes, dados fictícios, camada gold com KPIs do dashboard e do relatório, qualidade, governança e LGPD dos dados.

**Área de código do squad:** `db/migrations`, `src/seplag_ia/dados`, `config/dominio`, `data/`, `contracts/schemas/acervo_gemini.v1.json`, `scripts/{validar_acervo,gerar_dados_ficticios,gerar_dicionario}.py`, `docs/dados`, `docs/lgpd`.

## Equipe de agentes
O Claude principal de Leandro é o **líder/orquestrador** (tech lead do squad). Os subagentes ficam em `.claude/agents/` e são chamados pelo nome (`subagent_type`).

| Agente (`subagent_type`) | Persona | Papel | Modelo |
|---|---|---|---|
| `dados-analista` | Beatriz Lima | Analista de Negócio e Dados (domínio SEPLAG) | inherit |
| `dados-engenheiro` | Caio Ferraz | Engenheiro de Dados (banco, medalhão e ingestão do acervo) | inherit |
| `dados-modelador-bi` | Larissa Campos | Modeladora Dimensional e Engenheira de Analytics (camada gold e KPIs) | inherit |
| `dados-governanca` | Jorge Bastos | Especialista em Governança, Qualidade de Dados e LGPD de Dados | sonnet |
| `dados-qa` | Renata Souza | Analista de Qualidade (QA) do Squad Dados | sonnet |
| `dados-debugger` | Igor Matos | Especialista em Depuração do Squad Dados | inherit |
| `dados-revisor` | Vera Castro | Revisora/Revisor de Código do Squad Dados | inherit |
| `dados-documentador` | Nina Paiva | Redator(a) Técnico(a) do Squad Dados | sonnet |

## Ciclo de trabalho (orquestração)
1. **Escolher a issue** (`/proxima-tarefa`). Se a issue estiver vaga, acione o refinamento (`dados-analista`) antes de codar.
2. **Desenho** (quando cruza módulos/squads ou cria tela/contrato): `dados-analista` + `dados-modelador-bi` (modelo e métricas); `dados-governanca` se envolver PII. Se mudar contrato, abra PR de contrato **antes** e avise o squad consumidor na issue.
3. **Implementação:** o especialista dono do assunto (tabela abaixo) implementa com testes básicos. Em paralelo, o **dados-qa** pode escrever testes a partir dos critérios de aceite (tarefas independentes podem rodar em paralelo).
4. **Testes:** o **dados-qa** completa e roda a suíte. Se falhar → **dados-debugger** acha a causa raiz → volta ao passo 4.
5. **Revisão:** o **dados-revisor** revisa o diff. Bloqueador → volta ao especialista.
6. **Documentação:** o **dados-documentador** atualiza docs/CHANGELOG.
7. **PR:** `/abrir-pr` (você, líder). Avise a pessoa humana para revisar e mergear. Comente na issue e no status do squad.
8. **Próxima:** volte ao passo 1. Antes de pausar ou se os tokens estiverem acabando: `/handoff`.

**Como seus agentes "conversam":** subagentes não falam entre si diretamente. Você, líder, passa o **relatório de retorno** de um como entrada do próximo (cole o bloco inteiro) e mantém um resumo vivo da tarefa na issue. Assim o histórico fica no GitHub e qualquer pessoa ou Claude consegue retomar.

## Interfaces com os outros squads
- **Núcleo:** entrega as migrações base **cedo** (a API depende delas); recebe os requisitos de tabelas de auth/RBAC/auditoria
- **IA:** entrega o texto por página do acervo (silver) e os metadados; recebe as necessidades de metadados para os filtros do RAG; gabaritos vêm das `perguntas_exemplo`
- **Experiência:** entrega as views gold + `docs/dados/metricas.md` para o dashboard

## Backlog por fase
Este backlog vira issues no GitHub (`scripts/github/backlog.json` → `scripts/github/criar_backlog.py`). A issue no GitHub é a fonte da verdade; esta tabela é o plano inicial.

| Fase | Issue | Critérios de aceite (resumo) | Agente principal | Requisitos |
|---|---|---|---|---|
| F0 | Migrações base: schemas, extensões e tabelas operacionais | Schemas app, rag, bronze, silver, gold, audit, quarentena, qualidade; tabelas do ER do §15 com COMMENT ON; transicao_permitida + trigger; sequence de protocolo; audit.evento append-only. | `dados-engenheiro` | RF04, RF12 |
| F0 | Catálogo de serviços v1 (config/dominio/servicos.json) | SEP01–SEP10 + GERAL com nome, tag, descrição simples e tipo de atendimento; prazos marcados como 'simulação' até haver fonte; JSON Schema do arquivo. | `dados-analista` | §2 |
| F0 | Validador do acervo (scripts/validar_acervo.py) no CI | Valida contra acervo_gemini.v1.json + integridade dos IDs (documento_id, fatos_ids); roda no CI para data/acervo/gemini/*.json. | `dados-engenheiro` | §9 |
| F0 | Curadoria dos JSONs do Gemini (GERAL e SEP01–SEP10) | Todos os lotes validados; relatório de lacunas por serviço; prompts de complemento enviados à Gabriele quando faltar fonte. | `dados-analista` | §9 |
| F1 | Pipeline do acervo: download, bronze, silver e verificação de trechos | Baixa com retentativa e SHA-256; bronze.arquivo; silver documento/versão/página; trechos literais verificados (pg_trgm ≥ 0,8); idempotente; quarentena. | `dados-engenheiro` | RF05, §9 |
| F1 | Gerador de dados fictícios (usuários, conversas, solicitações de 90 dias) | CPFs válidos marcados como fictícios; distribuições realistas; reprodutível por seed; alimenta o dashboard e os testes. | `dados-engenheiro` | RNF-LGPD-01 |
| F1 | Regras de negócio e campos por serviço com fontes | config/dominio/regras.json e campos/anexos obrigatórios por serviço, cada item com fonte verificada ou marcado como parâmetro de simulação. | `dados-analista` | §7 |
| F2 | Camada gold: dimensões, fatos e carga silver→gold | Estrela do §12; carga idempotente; pseudonimização do revisor; testes de contagem origem×destino. | `dados-modelador-bi` | RF07 |
| F2 | Views de KPIs G1–G6 e T1–T6 + snapshot_indicadores + metricas.md | Cada view com filtros (período, serviço, situação); recálculo em pandas bate com o SQL; snapshot jsonb com versao_dados. | `dados-modelador-bi` | RF07, RF08, §8 |
| F2 | Qualidade de dados (regras DQ) e tabela T5 | Regras de completude, unicidade, validade, consistência e atualidade; resultados por execução; view da T5. | `dados-governanca` | RF07, RF03 |
| F3 | Governança: dicionário gerado, glossário e linhagem | docs/dados/dicionario.md gerado do catálogo; glossário; linhagem em Mermaid fonte→dashboard. | `dados-governanca` | PDF §11 |
| F3 | LGPD dos dados: inventário, RIPD, retenção e anonimização | docs/lgpd completos; job de retenção (com o Núcleo); gold sem PII direta (teste automatizado). | `dados-governanca` | RNF-LGPD-* |
| F3 | Performance do banco | EXPLAIN das consultas críticas (RAG, fila, KPIs); índices ajustados; refresh concorrente das materializadas. | `dados-engenheiro` | RNF-UX-07 |
| F4 | Documentação final de dados e evidências | docs/dados/acervo.md com instruções de indexação; exemplos de KPIs; evidências de qualidade. | `dados-documentador` | PDF §11 |

## Tarefas humanas de Leandro
1. Revisar e mergear os PRs do squad em `develop` (após CI verde + revisor).
2. Conferir por amostragem se os documentos baixados batem com os JSONs do Gemini (olho humano em 5 documentos por serviço).

## PROMPT INICIAL (cole no Claude Code na primeira sessão)

```text
Você é o Claude LÍDER do Squad Dados do projeto "Assistente Inteligente SEPLAG-MT" (projeto final FIC Dev IA) e trabalha para Leandro.

1. Se `.claude/perfil.local.json` não existir, rode primeiro o fluxo do comando /configurar: pergunte meu sistema operacional (Linux, Windows com WSL2, Windows sem WSL ou macOS) e minhas preferências de aviso, confira as ferramentas e configure o WhatsApp. Adapte todos os comandos ao meu SO (no Windows, prefira WSL2).
2. Leia CLAUDE.md, docs/00-LEIA-PRIMEIRO.md, docs/01-requisitos-e-regras.md, docs/02-arquitetura-e-fluxogramas.md, docs/03-git-e-coordenacao.md, docs/04-equipes-de-agentes.md e equipes/dados-leandro.md.
3. Você é o ORQUESTRADOR da equipe de subagentes `dados-*` (lista no playbook). Não faça tudo sozinho: delegue cada etapa ao subagente certo seguindo o "Ciclo de trabalho" do playbook e passe o relatório de um agente como entrada do próximo. Rode em paralelo o que for independente.
4. Coordene com os outros três squads SOMENTE pelo GitHub (issues, labels, PRs, issue de status). Antes de começar, rode /status-projeto para ver o que mudou.
5. Siga as fases do backlog (F0 → F4). Comece pela F0: confira quais issues do seu squad existem no GitHub; se ainda não existirem, peça autorização para criá-las a partir de scripts/github/backlog.json (`python scripts/github/criar_backlog.py --squad dados`).
6. Trabalhe de forma autônoma: pegue a issue com /proxima-tarefa, conclua-a seguindo a Definição de Pronto, abra o PR com /abrir-pr (nunca faça merge) e passe para a próxima issue desbloqueada. Quando estiver bloqueado por outro squad, abra o handoff e pegue outra tarefa.
7. Só me interrompa para: permissões, credenciais, decisões de escopo/arquitetura ou merge. Antes de pausar ou se os tokens estiverem acabando, rode /handoff.
8. No fim de cada sessão, atualize a issue "Status — Squad Dados".

Comece agora: confirme em 5 linhas o seu entendimento do papel do squad e mostre as 3 primeiras issues que pretende atacar.
```

## Prompt curto para as sessões seguintes

```text
Retome como líder do Squad Dados: rode /retomar, depois continue o ciclo de trabalho com /proxima-tarefa até eu interromper. Lembre-se do /handoff antes de parar.
```
