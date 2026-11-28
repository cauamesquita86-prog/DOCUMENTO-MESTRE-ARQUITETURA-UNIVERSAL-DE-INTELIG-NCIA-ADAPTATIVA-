# Guia de testes

Todos os comandos rodam a partir da raiz do repositório, com o ambiente virtual ativado e o projeto instalado (`pip install -e ".[dev]"`). Veja [INSTALACAO.md](INSTALACAO.md).

## O que é real, o que é simulado e o que é mock

| Tipo | Onde | O que prova | O que NÃO prova |
|---|---|---|---|
| **Execução real** | solucionadores exatos, núcleo, roteadores, memória SQLite, redação, configuração | que o código faz o que a especificação diz | nada sobre modelos de IA |
| **Simulação** | `SimulatedSpecialist` (testes de roteamento, benchmark, demonstração) | que o roteamento reage corretamente a especialistas com taxas de acerto, custo e latência conhecidas | desempenho com modelos reais |
| **Mock de rede** | `tests/test_adapters.py`: servidor HTTP local que imita os protocolos OpenAI-compatível e Anthropic | serialização, cabeçalhos, timeouts, erros HTTP e parsing dos adaptadores | que um provedor real aceita as chamadas (**não validado**) |

## Executar tudo

```bash
pytest
```

Resultado esperado: `114 passed, 1 skipped`. O teste ignorado é o de navegador (seção *e2e*), que exige configuração adicional.

## Por categoria

As categorias são marcadores definidos em `tests/conftest.py`. Um teste pode pertencer a mais de uma.

| Categoria | Comando | Contagem verificada* |
|---|---|---|
| Unitários | `pytest -m unit` | 62 |
| Integração | `pytest -m integration` | 40 |
| Segurança | `pytest -m security` | 18 |
| Regressão | `pytest -m regression` | 12 |
| Desempenho | `pytest -m performance` | 2 |
| Benchmark | `pytest -m benchmark` | 4 |
| Navegador | `pytest -m e2e` (ver abaixo) | 2 |

\*Contagens obtidas em Linux, Python 3.13, no commit desta documentação. Rode os comandos para conferir no seu ambiente.

### Unitários (`-m unit`)
* **Objetivo:** cada módulo isolado, ou seja, solucionadores, geradores de tarefas, roteadores, Page-Hinkley, circuit breaker, timeout e estatística.
* **Pré-requisitos:** nenhum.
* **Esperado:** todos passam em menos de 2 s.
* **Critério:** qualquer falha reprova.

### Integração (`-m integration`)
* **Objetivo:** núcleo + roteador + memória + portão de políticas; adaptadores contra servidor HTTP local; API da demonstração; exemplo do README.
* **Pré-requisitos:** porta TCP local livre (o servidor fictício usa uma porta aleatória).
* **Critério:** qualquer falha reprova.

### Segurança (`-m security`)
* **Objetivo:**
  * limites de entrada (sem `eval`; expressões gigantes rejeitadas);
  * snapshots maliciosos recusados;
  * segredos mascarados em erros, memória e auditoria;
  * configuração que nunca ecoa valores;
  * `.env` ignorado pelo Git;
  * nenhum padrão de credencial nos arquivos da demonstração;
  * entradas maliciosas na API da demonstração.
* **Critério:** qualquer falha reprova. Todos os "segredos" usados nos testes são **fictícios**, construídos no próprio teste.

### Regressão (`-m regression`)
* **Objetivo:** cada defeito confirmado na [auditoria](AUDITORIA.md) tem um teste que impede seu retorno.
* **Critério:** qualquer falha reprova.

### Desempenho (`-m performance`)
* **Objetivo:** detectar regressões grosseiras.
* **Limites:** > 1000 tarefas/s no núcleo; > 100 episódios/s na memória SQLite.
* **Medido em Linux:** ~21 000 tarefas/s e ~3 600 episódios/s (Linux); ~284 episódios/s medidos no Windows do GitHub Actions. Os valores variam com a máquina.
* **Critério:** abaixo do limite reprova. Os limites são folgados de propósito.

### Benchmark (`-m benchmark`)
* **Objetivo:** reprodutibilidade (mesma semente, mesmas métricas), tarefas idênticas entre estratégias e oráculo como limite superior.
* **Reproduzir o experimento completo** (≈ 1 min):
  ```bash
  python -m maestro.benchmark --seeds 10 --extras --out /tmp/resultados
  ```
  Compare `/tmp/resultados/RESULTS.md` com [`benchmarks/results/RESULTS.md`](../benchmarks/results/RESULTS.md). Todas as métricas devem coincidir, exceto `routing_overhead_us`, que é tempo de relógio real.

### Navegador (`-m e2e`) — opcional
* **Objetivo:** a demonstração local abre em viewport de celular, com os mesmos cabeçalhos de segurança, e o laboratório executa o código Python real via Pyodide.
* **Pré-requisitos:**
  * `pip install -e ".[dev,e2e]"` e `python -m playwright install chromium`;
  * uma cópia local do Pyodide 0.26.4 na variável `PYODIDE_DIR`. O passo exato está no job `e2e` de [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
* **Sem esses pré-requisitos:** o teste é ignorado (`skipped`), não reprovado.

## Cobertura

```bash
pytest --cov=maestro --cov-report=term-missing
```

## Análise estática

```bash
ruff check src tests scripts examples
```

## O que roda na CI

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) roda a cada push e Pull Request:

* varredura de segredos (Gitleaks, histórico completo);
* ruff;
* testes com cobertura em Linux, Windows e macOS (Python 3.10 a 3.13);
* exemplo do README;
* benchmark de fumaça;
* `pip-audit` em ambiente isolado;
* verificação do build da demonstração;
* testes de navegador.
