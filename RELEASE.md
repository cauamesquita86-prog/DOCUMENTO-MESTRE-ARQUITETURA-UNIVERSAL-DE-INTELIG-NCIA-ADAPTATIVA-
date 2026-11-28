# Processo de release

1. `main` com CI e CodeQL verdes no commit a publicar.
2. `CHANGELOG.md` com a seção da versão; versão igual em `pyproject.toml` e `src/maestro/__init__.py`.
3. Verificar: `python -m maestro doctor`, `pytest -q`, `python scripts/mutation_check.py`, instalação limpa (job da CI).
4. **Bloqueador atual: licença.** Sem `LICENSE`, não publicar release "pronta para uso" nem aceitar contribuições.
5. Tag anotada `vX.Y.Z` no commit verificado e release no GitHub com as notas do CHANGELOG e as limitações conhecidas.
