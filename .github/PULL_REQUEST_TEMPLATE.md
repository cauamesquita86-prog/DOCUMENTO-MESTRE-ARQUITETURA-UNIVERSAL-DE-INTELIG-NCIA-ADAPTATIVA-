<!-- English or Portuguese / Inglês ou português -->
## What changes and why / O que muda e por quê

## How it was verified / Como foi verificado
- [ ] `pytest` passes locally (paste the final summary) / passa localmente (cole o resumo final)
- [ ] `ruff check src tests scripts examples` without errors / sem erros
- [ ] If I touched the router or the benchmark: ran `python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results` and updated the results, even if they got worse / Se mexi no roteador ou no benchmark: rodei o comando acima e atualizei os resultados, inclusive se pioraram
- [ ] Documentation and `CHANGELOG.md` updated; English and Portuguese kept in sync (`README.md` ⇄ `README.pt-BR.md`, `docs/en/` ⇄ original, interface text ⇄ `web/i18n.js`) / Documentação e `CHANGELOG.md` atualizados; inglês e português sincronizados

## Classification / Classificação
- [ ] Implemented and tested / Implementado e testado
- [ ] Experimental (documented as such) / Experimental (documentado como tal)

## Security / Segurança
- [ ] No secret, token or personal data in the diff / Nenhum segredo, token ou dado pessoal no diff
