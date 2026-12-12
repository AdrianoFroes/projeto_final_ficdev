---
description: Panorama do projeto inteiro pelo GitHub (todas as equipes) e do seu squad
---
Monte um panorama objetivo do projeto, sem modificar nada:

1. `git fetch --all --prune` e `git log origin/develop --oneline -20`.
2. `gh pr list --state open --json number,title,author,labels,isDraft,reviewDecision,statusCheckRollup` (PRs abertos de todos os squads, com o estado do CI).
3. `gh issue list --state open --label bloqueado` e `gh issue list --state open --label tipo:handoff`.
4. Para cada squad (nucleo, dados, ia, experiencia): o último comentário da issue fixada "Status — Squad X" (`gh issue list --label status --json number,title` e depois `gh issue view N --comments`).
5. Milestone atual: `gh api repos/{owner}/{repo}/milestones --jq '.[] | {title, open_issues, closed_issues, due_on}'`.

Responda em uma tabela por squad (feito / em andamento / bloqueios) + uma seção "O que depende de MIM (squad atual)" + "Riscos". Máximo de 30 linhas.
