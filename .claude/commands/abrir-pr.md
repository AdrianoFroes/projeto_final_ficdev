---
description: Valida a DoD e abre o Pull Request da branch atual para develop
---
1. Confirme que você não está em `main` nem em `develop`.
2. Rode e mostre os resultados: `ruff check .`, `ruff format --check .`, `pytest -q`, `python scripts/verificar_segredos.py` (se existir).
3. Se algo falhar, NÃO abra o PR: acione o subagente debugger do seu squad e corrija.
4. Acione o subagente **revisor** do seu squad com o diff (`git diff origin/develop...HEAD`). Se ele apontar bloqueadores, corrija antes.
5. `git fetch origin && git merge origin/develop` (sem rebase se já houver PR) e rode os testes de novo.
6. `git push -u origin <branch>`.
7. Crie o PR com `gh pr create --base develop --title "<conventional commit>" --body-file <arquivo temporário>`, seguindo `.github/pull_request_template.md`: o quê/por quê, como testar, evidências, relatório do revisor, checklist da DoD, `Closes #N`, labels do squad e da fase. Use `--draft` se ainda faltar algo.
8. Se tocou `contracts/`, `db/migrations/`, `src/seplag_ia/core/` ou segurança, mencione o CODEOWNER do outro squad no corpo do PR.
9. Comente na issue o link do PR. Nunca faça merge.
