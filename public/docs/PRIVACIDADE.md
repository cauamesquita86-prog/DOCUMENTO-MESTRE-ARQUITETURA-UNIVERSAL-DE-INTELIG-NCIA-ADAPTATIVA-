# Privacidade dos metadados do repositório

## Situação verificada (2026-11-29)

| Item | Resultado |
|---|---|
| Commits com e-mail pessoal (Gmail) como autor | **1 de 5**: `ef9f4fc` ("Initial commit"), criado pela interface web do GitHub |
| Demais commits | autor "Claude", e-mail `noreply` institucional; committer do commit inicial é o `noreply` do GitHub |
| Outros dados pessoais no conteúdo | nenhum e-mail ou telefone nos arquivos de nenhum commit |
| Exposição | **pública**: o repositório é público e o e-mail aparece em `git log` e na API do GitHub |

## O que o GitHub permite

O GitHub **não altera metadados de commits existentes**. A configuração *Keep my email address private* (Settings → Emails) faz duas coisas:

* os commits feitos **pela interface web** a partir de então usam `ID+usuario@users.noreply.github.com`;
* marcada junto com *Block command line pushes that expose my email*, recusa pushes que contenham o e-mail pessoal.

Ela não reescreve o commit já existente.

Para commits locais futuros, use o endereço `noreply` exibido nessa mesma página:

```bash
git config --global user.email "<ID>+<usuario>@users.noreply.github.com"
```

## Alternativas

**A — Preservar o histórico (recomendada).** Ativar a privacidade e o bloqueio acima, e usar o `noreply` daqui em diante. Nenhum hash muda.

* Limitação: o e-mail continua visível no commit `ef9f4fc`.
* Mitigação parcial: um e-mail de cadastro de conta já é tipicamente conhecido por quem interage com a conta, e não dá acesso a nada. Se ele for sensível (usado em outros serviços como identificador de login), considere a alternativa B.

**B — Reescrever o histórico (exige autorização específica).**

1. Backup: `git clone --mirror`.
2. `git filter-repo --mailmap` trocando apenas o e-mail do autor de `ef9f4fc`.
3. Conferir que árvores e conteúdos ficaram idênticos (só os hashes mudam).
4. Força o push em `main` e na branch de trabalho.

Impactos:

* **todos os 5 hashes mudam**, inclusive os citados na documentação e em `build.json`;
* clones e forks existentes divergem e precisam ser reclonados;
* links para commits antigos quebram;
* **cópias já feitas por terceiros, caches e o arquivo do GitHub não são apagados**, ou seja, a reescrita reduz a exposição futura, mas não a desfaz.

Recomendação: **Alternativa A**. A B só se justifica se o e-mail precisar ser retirado da visão pública, ciente de que exposições já ocorridas não são revertidas.
