# ADR-002 — Hospedagem gratuita: Vercel (API) + Streamlit Community Cloud (web) + Neon (Postgres)

**Status:** aceito, com limites **a conferir** pelo `nucleo-devops` na F0 · **Decisor:** Gabriele

## Contexto
A equipe quer a Vercel (gratuita, integrada ao GitHub). A Vercel executa funções serverless; o Streamlit precisa de servidor contínuo com WebSocket e **não roda na Vercel**.

## Decisão
- **API FastAPI na Vercel** (runtime Python, entrada `api/index.py`, preview por branch, Cron diário).
- **Web Streamlit no Streamlit Community Cloud** (gratuito, deploy automático do GitHub, `secrets` próprios).
- **Postgres no Neon** pela integração da Vercel Marketplace (suporta pgvector e pgcrypto).

## Restrições que viram regra de código
Corpo da requisição ≤ 4,5 MB (upload ≤ 4 MB) · sem disco persistente (arquivos em `bytea`) · duração máxima por função (etapas idempotentes e retomáveis) · pacote ≤ 250 MB (nada de torch) · Cron do plano Hobby com frequência diária. **Os números exatos devem ser conferidos na documentação atual e anotados aqui.**

## Plano B
Render (citado na Aula 17 de Python): API e web como serviços Docker gratuitos. Eles hibernam por inatividade, o que é aceitável para demonstração.

## Consequências
Dois domínios (CORS configurado), três painéis de deploy e segredos em três lugares (documentar em `docs/infra.md`).
