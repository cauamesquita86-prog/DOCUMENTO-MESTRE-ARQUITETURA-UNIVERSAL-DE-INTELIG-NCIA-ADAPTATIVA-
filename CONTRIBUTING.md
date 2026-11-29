# Contributing / Contribuindo

**Language / Idioma:** [English](#english) · [Português (Brasil)](#português-brasil)

## English

> **Note:** the project has no license yet ([docs/en/LICENSING.md](docs/en/LICENSING.md)). Issues and discussions are
> welcome; code Pull Requests can only be merged after the license is defined.

### Core guideline

From the master document: do not invent results, do not hide limitations, do not replace validation with promotional
arguments. In practice:

1. **Every performance claim cites a reproducible experiment** in this repository (command + seed + result file).
2. **Every new component brings:** a specification (docstring/document), implementation, tests and an objective
   acceptance criterion.
3. **Router changes** must run the full benchmark and update `benchmarks/results/` in the same PR. If the result gets
   worse, say so.
4. **Do not tune hyperparameters on the evaluation scenarios** without declaring it explicitly; prefer a separate
   validation set.
5. Complexity needs justification: a new component must solve a measured problem.

### Workflow

1. Open an issue with the appropriate template (bug or feature) before large pieces of work.
2. Fork and create a branch from `main`.
3. Environment: [docs/en/INSTALL.md](docs/en/INSTALL.md).
4. Before the PR:

```bash
pytest
ruff check src tests scripts examples
python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results   # only if you touched routing/benchmark
```

5. Open the Pull Request following the template. **No contribution is merged without human review and green CI.**

To reproduce a bug, give the exact commands, the seed (if the benchmark is involved), the operating system, the Python
version and the commit. Remove secrets and personal data from the output.

* Code and identifiers in English; documentation in **English and Portuguese** (keep `README.md` and
  `README.pt-BR.md`, and each translated document in `docs/en/` with its Portuguese counterpart, in sync; see
  [docs/GLOSSARY.md](docs/GLOSSARY.md)).
* Interface text: add it in Portuguese in the HTML/JS and its English translation in `src/maestro/web/i18n.js`;
  `tests/test_i18n.py` fails if a static interface text has no translation.
* No new runtime dependencies without prior discussion.
* Update `CHANGELOG.md` and, if applicable, `docs/HIPOTESES.md`.
* Issues and PRs may be written in English or Portuguese.

---

## Português (Brasil)

> **Atenção:** o projeto ainda não tem licença ([docs/LICENCA.md](docs/LICENCA.md)). Issues e discussões são bem-vindas; Pull Requests de código só poderão ser incorporados depois que a licença for definida.

### Diretriz fundamental

Do documento-mestre: não inventar resultados, não esconder limitações, não
substituir validação por argumentos promocionais. Na prática:

1. **Toda afirmação de desempenho cita um experimento reproduzível** deste
   repositório (comando + semente + arquivo de resultado).
2. **Todo componente novo traz:** especificação (docstring/documento),
   implementação, testes e critério objetivo de aceitação.
3. **Mudanças no roteador** devem rodar o benchmark completo e atualizar
   `benchmarks/results/` no mesmo PR. Se o resultado piorar, diga.
4. **Não ajustar hiperparâmetros com base nos cenários de avaliação** sem
   declarar isso explicitamente; prefira um conjunto de validação separado.
5. Complexidade precisa de justificativa: um componente novo deve resolver
   um problema medido.

### Fluxo

1. Abra uma issue com o modelo adequado (bug ou funcionalidade) antes de trabalhos grandes.
2. Faça um fork e crie uma branch a partir de `main`.
3. Ambiente: [docs/INSTALACAO.md](docs/INSTALACAO.md).
4. Antes do PR:

```bash
pytest
ruff check src tests scripts examples
python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results   # só se mexeu em roteamento/benchmark
```

5. Abra o Pull Request seguindo o modelo. **Nenhuma contribuição é incorporada sem revisão humana e CI verde.**

Para reproduzir um bug, informe os comandos exatos, a semente (se envolver o benchmark), o sistema operacional, a versão do Python e o commit. Remova segredos e dados pessoais da saída.

* Código e identificadores em inglês; documentação em **inglês e português** (mantenha sincronizados o `README.md` e o
  `README.pt-BR.md`, e cada documento traduzido em `docs/en/` com o original em português; veja
  [docs/GLOSSARY.md](docs/GLOSSARY.md)).
* Textos da interface: escreva em português no HTML/JS e a tradução em inglês em `src/maestro/web/i18n.js`;
  o `tests/test_i18n.py` falha se um texto fixo da interface ficar sem tradução.
* Sem dependências de execução novas sem discussão prévia.
* Atualize `CHANGELOG.md` e, se aplicável, `docs/HIPOTESES.md`.
* Issues e PRs podem ser escritos em português ou inglês.
