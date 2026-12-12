---
description: Escolhe e inicia a próxima issue do seu squad (cria branch, atribui, move no board)
argument-hint: "[número da issue opcional]"
---
1. Leia `.claude/perfil.local.json` para saber o squad.
2. Se veio um número em $ARGUMENTS, use essa issue. Senão, liste as candidatas: `gh issue list --label squad:<squad> --state open --search "no:assignee -label:bloqueado" --json number,title,labels,milestone` e escolha pela ordem: menor fase (F0 antes de F1…), `prio:alta`, dependências satisfeitas (leia o corpo da issue e confira se as issues citadas como pré-requisito estão fechadas).
3. Mostre a escolha e o motivo em 3 linhas.
4. `gh issue edit N --add-assignee @me` e comente: "Iniciando — branch `<tipo>/<squad>/N-<slug>` (Claude de <nome>)".
5. `git fetch origin && git switch -c <tipo>/<squad>/N-<slug> origin/develop`.
6. Siga o ciclo do playbook do squad (`equipes/<squad>.md`, seção "Ciclo de trabalho"), delegando aos subagentes certos.
