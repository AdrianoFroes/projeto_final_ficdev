---
description: Retoma o trabalho depois de pausa ou reset de tokens, a partir do último handoff
---
1. `git fetch --all --prune` e `git status`.
2. Descubra a issue em andamento: `gh issue list --assignee @me --state open` e leia o último comentário de handoff (`gh issue view N --comments`).
3. `git switch <branch do handoff>` e `git merge origin/develop` se `develop` avançou (rode os testes depois).
4. Rode `/status-projeto` resumido (só o que mudou desde o handoff e afeta você).
5. Apresente em 5 linhas: onde parou, o que mudou no projeto, o próximo passo. Continue a partir do "Falta" do handoff.
