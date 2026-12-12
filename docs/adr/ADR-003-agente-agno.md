# ADR-003 — Agno para o agente (Agent no chat, Workflow na solicitação)

**Status:** aceito; parâmetros finais após o spike da F0 (Squad IA)

## Decisão
- **Chat:** `agno.Agent` com `gpt-5.6-luna`, ferramentas `buscar_acervo`, `consultar_servico`, `consultar_andamento`; teto de 8 chamadas de ferramenta; chamadas paralelas desligadas (lição do Desafio 01: o único erro observado ocorreu com elas ligadas); memória = histórico com janela + resumo, isolada por conversa.
- **Solicitação:** Agno Workflow com etapas determinísticas e checkpoint no banco; o LLM atua só em classificação, extração e redação.
- **Controle:** estados, permissões, cálculos e liberação ficam em `dominio/`; o agente não tem ferramentas de decisão.
- **Sessões:** `PostgresDb` do Agno no mesmo Postgres (schema `agno`).

## Alternativas
LangChain (Agentes Aulas 02–03) e CrewAI (Aulas 04–05): equipes multiagente não são necessárias para um fluxo com etapas conhecidas e aumentariam custo e latência.
