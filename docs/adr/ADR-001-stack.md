# ADR-001 — Stack tecnológica restrita ao conteúdo do curso

**Status:** aceito (12/12/2026) · **Decisor:** Gabriele (Squad Núcleo)

## Contexto
O professor exige usar o que foi visto nos módulos (Python para IA, Fundamentos de Dados, IA Generativa, Agentes). O produto precisa de API, interface web, RAG, agente, banco relacional + vetorial + analítico, e-mail e dashboards.

## Decisão
Python 3.12, FastAPI, Streamlit, Agno, OpenAI (luna/terra, embeddings, STT/TTS, moderação), PostgreSQL 16 com pgvector/pgcrypto/unaccent/pg_trgm, SQLAlchemy + psycopg, pandas, pymupdf, smtplib, Docker Compose e pytest. A tabela completa, com as aulas de origem, está em `docs/01-requisitos-e-regras.md` §3.

**Ferramentas de engenharia fora do produto:** ruff, pre-commit, GitHub Actions, gh, Claude Code e `jsonschema` (validação dos contratos). Uso **a confirmar com o professor** pela Gabriele.

## Alternativas descartadas
- LangChain/CrewAI: vistos no curso, mas mais pesados para serverless; o Agno foi o framework do Desafio 01 de Agentes (com memória e guardrails).
- LangFlow/n8n: exigem servidor próprio sem hospedagem gratuita estável.
- ChromaDB/FAISS: um único Postgres resolve OLTP, vetores e analítico, com transações e backup únicos.

## Consequências
Menos peças para operar; toda lib nova exige ADR.
