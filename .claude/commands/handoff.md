---
description: Registra handoff na issue antes de parar (fim de sessão, limite de tokens ou troca de tarefa)
---
Antes de encerrar, registre o estado para que qualquer pessoa ou Claude continue:

1. Faça commit do trabalho em andamento na branch (`wip:` não é permitido; use um commit convencional honesto, ex.: `feat(rag): implementa fusão RRF (parcial) (#20)`) e `git push -u origin <branch>`.
2. Comente na issue atual:
```
### Handoff <AAAA-MM-DD HH:MM> — <nome>/<squad>
**Branch:** <branch> (último commit <sha curto>)
**Feito:** ...
**Falta:** ... (em ordem)
**Como retomar:** comandos exatos / arquivos a abrir
**Testes:** passando? quais falham e por quê
**Dúvidas/bloqueios:** ...
```
3. Atualize a issue fixada "Status — Squad <x>" com o modelo de `docs/03-git-e-coordenacao.md` §6.
