# Contribuindo

> Antes de aceitar contribuições externas é preciso definir a licença
> (ver [docs/LICENCA.md](docs/LICENCA.md)).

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

```bash
pip install -e ".[dev]"
pytest
python -m maestro.benchmark --seeds 10 --ablation --out benchmarks/results
```

* Código e identificadores em inglês; documentação em português.
* Sem dependências de execução novas sem discussão prévia.
* Atualize `CHANGELOG.md` e, se aplicável, `docs/HIPOTESES.md`.
