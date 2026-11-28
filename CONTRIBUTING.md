# Contribuindo

> **Atenção:** o projeto ainda não tem licença ([docs/LICENCA.md](docs/LICENCA.md)). Issues e discussões são bem-vindas; Pull Requests de código só poderão ser incorporados depois que a licença for definida.

## Diretriz fundamental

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

## Fluxo

1. Abra uma issue com o modelo adequado (bug ou funcionalidade) antes de trabalhos grandes.
2. Faça um fork e crie uma branch a partir de `claude/adaptive-intelligence-architecture-u7zuhm`.
3. Ambiente: [docs/INSTALACAO.md](docs/INSTALACAO.md).
4. Antes do PR:

```bash
pytest
ruff check src tests scripts examples
python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results   # só se mexeu em roteamento/benchmark
```

5. Abra o Pull Request seguindo o modelo. **Nenhuma contribuição é incorporada sem revisão humana e CI verde.**

Para reproduzir um bug, informe os comandos exatos, a semente (se envolver o benchmark), o sistema operacional, a versão do Python e o commit. Remova segredos e dados pessoais da saída.

* Código e identificadores em inglês; documentação em português.
* Sem dependências de execução novas sem discussão prévia.
* Atualize `CHANGELOG.md` e, se aplicável, `docs/HIPOTESES.md`.
