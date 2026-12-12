# ADR-004 — ETL/ELT em Python + SQL (sem Apache Hop em produção)

**Status:** aceito

## Contexto
O Apache Hop foi visto no módulo de Dados, mas exige runtime Java e servidor próprio, sem hospedagem gratuita compatível com a Vercel ou o Neon.

## Decisão
Arquitetura medalhão no próprio Postgres: **ETL na ingestão** (Python: extração, validação, quarentena, pseudonimização) e **ELT no banco** (SQL versionado: silver → gold, views de KPI). Mesmo padrão híbrido da resolução do Desafio de Dados 2 (`id_execucao`, `origem_dado`, `data_ingestao`, quarentena), com código testável no CI.

## Consequências
Sem interface gráfica de pipeline: a linhagem e o catálogo são documentados em `docs/dados/` (Mermaid + dicionário gerado do `COMMENT ON`). O Hop e o OpenMetadata ficam como evolução documentada no relatório técnico.
