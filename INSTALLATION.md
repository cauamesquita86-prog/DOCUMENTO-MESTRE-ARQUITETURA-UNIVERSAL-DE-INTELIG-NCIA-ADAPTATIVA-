# Instalação

Resumo; o passo a passo por sistema operacional (Linux, macOS, Windows, sem Git) está em
[docs/INSTALACAO.md](docs/INSTALACAO.md).

| Uso | Comando |
|---|---|
| Biblioteca + CLI + vitrine | `pip install -e .` |
| Desenvolvimento (testes, cobertura, ruff) | `pip install -e ".[dev]"` |
| Teste de interface no navegador | `pip install -e ".[dev,e2e]" && python -m playwright install chromium` |
| Contêiner da vitrine | `docker build -t maestro-vitrine . && docker run --rm -p 8000:8000 maestro-vitrine` |

Verificação: `python -m maestro doctor` deve terminar com "Ambiente pronto.".

Dependências de execução: **nenhuma** (somente a biblioteca padrão do Python 3.10+).
No Windows, os limites de memória e CPU dos processos isolados não estão disponíveis (o `doctor` avisa).
