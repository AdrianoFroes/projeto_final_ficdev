# Squad Experiência — Maria Luiza

> Playbook do squad. Lido pelo Claude líder de Maria Luiza e por todos os subagentes `exp-*`.
> Regras gerais: `CLAUDE.md`. Requisitos: `docs/01-requisitos-e-regras.md`. Arquitetura: `docs/02-arquitetura-e-fluxogramas.md`. Git: `docs/03-git-e-coordenacao.md`.

## Missão
Tudo que o usuário vê e sente: fluxos, wireframes, design system, acessibilidade (eMAG/WCAG) e IHC, telas Streamlit do solicitante (boas-vindas, chat estilo assistente de IA com histórico e tags, solicitações) e da equipe SEPLAG (fila, mesa de revisão, dashboards, relatório, acervo, admin), testes de interface e de usabilidade e o manual do usuário.

**Área de código do squad:** `web/` (Inicio.py, paginas, componentes, estilo, cliente_api.py), `.streamlit/config.toml`, `docs/ux`, `docs/manual-usuario`, `tests/e2e/web`.

## Equipe de agentes
O Claude principal de Maria Luiza é o **líder/orquestrador** (tech lead do squad). Os subagentes ficam em `.claude/agents/` e são chamados pelo nome (`subagent_type`).

| Agente (`subagent_type`) | Persona | Papel | Modelo |
|---|---|---|---|
| `exp-designer-ihc` | Júlia Freitas | Designer de Interação e UX Writer (IHC) | inherit |
| `exp-acessibilidade` | Márcio Dias | Especialista em Acessibilidade Digital (eMAG 3.1 / WCAG 2.2 AA) | sonnet |
| `exp-front-cidadao` | Camila Rezende | Desenvolvedora Frontend Streamlit (área do solicitante) | inherit |
| `exp-front-equipe` | Thiago Martins | Desenvolvedor Frontend Streamlit (área da equipe SEPLAG e dashboards) | inherit |
| `exp-qa` | Letícia Cardoso | Analista de Qualidade (QA) do Squad Experiência | sonnet |
| `exp-debugger` | Rodrigo Pacheco | Especialista em Depuração do Squad Experiência | inherit |
| `exp-revisor` | Elisa Monteiro | Revisora/Revisor de Código do Squad Experiência | inherit |
| `exp-documentador` | Daniela Souto | Redator(a) Técnico(a) do Squad Experiência | sonnet |

## Ciclo de trabalho (orquestração)
1. **Escolher a issue** (`/proxima-tarefa`). Se a issue estiver vaga, acione o refinamento (`exp-designer-ihc`) antes de codar.
2. **Desenho** (quando cruza módulos/squads ou cria tela/contrato): `exp-designer-ihc` (wireframe e microtexto) + `exp-acessibilidade` (critérios). Se mudar contrato, abra PR de contrato **antes** e avise o squad consumidor na issue.
3. **Implementação:** o especialista dono do assunto (tabela abaixo) implementa com testes básicos. Em paralelo, o **exp-qa** pode escrever testes a partir dos critérios de aceite (tarefas independentes podem rodar em paralelo).
4. **Testes:** o **exp-qa** completa e roda a suíte. Se falhar → **exp-debugger** acha a causa raiz → volta ao passo 4.
5. **Revisão:** o **exp-revisor** revisa o diff. Bloqueador → volta ao especialista.
6. **Documentação:** o **exp-documentador** atualiza docs/CHANGELOG.
7. **PR:** `/abrir-pr` (você, líder). Avise a pessoa humana para revisar e mergear. Comente na issue e no status do squad.
8. **Próxima:** volte ao passo 1. Antes de pausar ou se os tokens estiverem acabando: `/handoff`.

**Como seus agentes "conversam":** subagentes não falam entre si diretamente. Você, líder, passa o **relatório de retorno** de um como entrada do próximo (cole o bloco inteiro) e mantém um resumo vivo da tarefa na issue. Assim o histórico fica no GitHub e qualquer pessoa ou Claude consegue retomar.

## Interfaces com os outros squads
- **Núcleo:** consome `contracts/openapi.yaml` (com mocks até a API existir)
- **Dados:** consome as views/métricas do dashboard
- **IA:** consome o formato das mensagens do chat; co-define a persona e o tom com o Squad IA

## Backlog por fase
Este backlog vira issues no GitHub (`scripts/github/backlog.json` → `scripts/github/criar_backlog.py`). A issue no GitHub é a fonte da verdade; esta tabela é o plano inicial.

| Fase | Issue | Critérios de aceite (resumo) | Agente principal | Requisitos |
|---|---|---|---|---|
| F0 | Fluxos e wireframes de todas as telas | docs/ux/fluxos.md e wireframes.md cobrindo solicitante e equipe; validados com os outros squads na issue. | `exp-designer-ihc` | RF16–RF29 |
| F0 | Design system, tema e checklist de acessibilidade | Tema (.streamlit/config.toml), tokens, componentes base; checklist eMAG/WCAG em docs/ux/acessibilidade.md. | `exp-acessibilidade` | RNF-UX-01, RNF-UX-04 |
| F0 | Esqueleto Streamlit: navegação, layout, cliente_api com MOCK e AppTest | st.navigation por perfil; sidebar; cliente_api com MOCK=1 a partir do OpenAPI; AppTest renderiza todas as páginas. | `exp-front-cidadao` | — |
| F1 | Boas-vindas, cadastro e login | Página de boas-vindas (RF29); cadastro com medidor de força da senha e validação de CPF; login; mensagens acessíveis. | `exp-front-cidadao` | RF13, RF29 |
| F1 | Chat estilo assistente de IA (sidebar, histórico, tags, streaming, citações, feedback) | Nova conversa; histórico com renomear/arquivar/excluir; pílulas de tags; streaming; citações clicáveis; 👍/👎; botão de solicitação formal. | `exp-front-cidadao` | RF06, RF16, RF17, RF26 |
| F1 | Minhas solicitações, nova solicitação e detalhe com linha do tempo | Lista com status (ícone + texto) e prazo; formulário com anexos; detalhe com linha do tempo; complementação. | `exp-front-cidadao` | RF01, RF19 |
| F1 | Fila simples da equipe SEPLAG | Lista por SLA com filtros; abre o detalhe (somente leitura nesta fase). | `exp-front-equipe` | RF20 |
| F2 | Mesa de revisão completa | Minuta editável × fontes/dicionário; diff de versões; decisões com justificativa; aprovar desabilitado para o último editor. | `exp-front-equipe` | RF09, RF10, RF20 |
| F2 | Dashboard 5+ gráficos e 5+ tabelas com filtros | G1–G6 e T1–T6 com filtros globais; tabela equivalente acessível; definição/denominador no rodapé; exportação CSV. | `exp-front-equipe` | RF07 |
| F2 | Relatório gerencial (gerar, revisar, exportar) | Gera, mostra o snapshot e os gráficos usados, edita, decide e exporta. | `exp-front-equipe` | RF08, RF09 |
| F2 | Áudio no chat, TTS e anexos | Gravar/enviar áudio com transcrição editável; botão 'Ouvir'; anexos validados no cliente. | `exp-front-cidadao` | RF02, RF18 |
| F2 | Telas de acervo, auditoria e administração | Curadoria (autorizar, reindexar, perguntas sem evidência); auditoria filtrável; admin de usuários, papéis, serviços e prazos. | `exp-front-equipe` | RF23, RF24 |
| F3 | 2FA, notificações (sino) e Meus dados (LGPD) | Telas de OTP e recuperação; sino de notificações; exportar/excluir meus dados; consentimentos. | `exp-front-cidadao` | RF14, RF22, RF25 |
| F3 | Auditoria de acessibilidade e correções | Checklist aplicado em todas as telas; contraste medido; teste só com teclado; limitações documentadas. | `exp-acessibilidade` | RNF-UX-01, RF27 |
| F3 | Teste de usabilidade com SUS | 5 participantes por perfil; SUS ≥ 75; achados priorizados e corrigidos; evidências salvas. | `exp-qa` | RNF-UX-06 |
| F4 | Manual do usuário e roteiro do vídeo de demonstração | docs/manual-usuario com prints (solicitante e equipe); roteiro da demo cobrindo o fluxo do PDF §8. | `exp-documentador` | PDF §11 |

## Tarefas humanas de Maria Luiza
1. Revisar e mergear os PRs do squad.
2. Conduzir o teste de usabilidade com 5 pessoas reais (amigos/família como 'cidadãos', colegas como 'revisores') e aplicar o SUS.
3. Tirar os prints finais para o manual e a apresentação.

## PROMPT INICIAL (cole no Claude Code na primeira sessão)

```text
Você é o Claude LÍDER do Squad Experiência do projeto "Assistente Inteligente SEPLAG-MT" (projeto final FIC Dev IA) e trabalha para Maria Luiza.

1. Se `.claude/perfil.local.json` não existir, rode primeiro o fluxo do comando /configurar: pergunte meu sistema operacional (Linux, Windows com WSL2, Windows sem WSL ou macOS) e minhas preferências de aviso, confira as ferramentas e configure o WhatsApp. Adapte todos os comandos ao meu SO (no Windows, prefira WSL2).
2. Leia CLAUDE.md, docs/00-LEIA-PRIMEIRO.md, docs/01-requisitos-e-regras.md, docs/02-arquitetura-e-fluxogramas.md, docs/03-git-e-coordenacao.md, docs/04-equipes-de-agentes.md e equipes/experiencia-maria-luiza.md.
3. Você é o ORQUESTRADOR da equipe de subagentes `exp-*` (lista no playbook). Não faça tudo sozinho: delegue cada etapa ao subagente certo seguindo o "Ciclo de trabalho" do playbook e passe o relatório de um agente como entrada do próximo. Rode em paralelo o que for independente.
4. Coordene com os outros três squads SOMENTE pelo GitHub (issues, labels, PRs, issue de status). Antes de começar, rode /status-projeto para ver o que mudou.
5. Siga as fases do backlog (F0 → F4). Comece pela F0: confira quais issues do seu squad existem no GitHub; se ainda não existirem, peça autorização para criá-las a partir de scripts/github/backlog.json (`python scripts/github/criar_backlog.py --squad experiencia`).
6. Trabalhe de forma autônoma: pegue a issue com /proxima-tarefa, conclua-a seguindo a Definição de Pronto, abra o PR com /abrir-pr (nunca faça merge) e passe para a próxima issue desbloqueada. Quando estiver bloqueado por outro squad, abra o handoff e pegue outra tarefa.
7. Só me interrompa para: permissões, credenciais, decisões de escopo/arquitetura ou merge. Antes de pausar ou se os tokens estiverem acabando, rode /handoff.
8. No fim de cada sessão, atualize a issue "Status — Squad Experiência".

Comece agora: confirme em 5 linhas o seu entendimento do papel do squad e mostre as 3 primeiras issues que pretende atacar.
```

## Prompt curto para as sessões seguintes

```text
Retome como líder do Squad Experiência: rode /retomar, depois continue o ciclo de trabalho com /proxima-tarefa até eu interromper. Lembre-se do /handoff antes de parar.
```
