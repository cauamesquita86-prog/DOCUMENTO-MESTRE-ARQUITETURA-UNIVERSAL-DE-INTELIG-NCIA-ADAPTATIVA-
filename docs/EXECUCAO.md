# Execução

O Maestro é uma **biblioteca Python**, não um serviço. Ele é usado de quatro formas:

## 0. Linha de comando

```bash
python -m maestro doctor   # diagnóstico: Python, SQLite, memória, isolamento por processo, limites
python -m maestro demo     # especialistas em processos isolados com falhas reais (trava, morre), decisões e estado
python -m maestro bench --seeds 3 --scenarios drift
```

Depois de `pip install -e .`, o comando `maestro` faz o mesmo (`maestro demo`).

## 1. Exemplo mínimo (componentes reais, sem rede)

```bash
python examples/quickstart.py
```

## 2. Na sua aplicação

```python
from maestro import AdaptiveRouter, Coordinator, ExperienceStore, Task, ToolSpecialist

with ExperienceStore("maestro.sqlite3", namespace="minha-app") as memoria:
    nucleo = Coordinator([ToolSpecialist()], AdaptiveRouter(), memory=memoria)
    r = nucleo.run(Task("t1", "math.arith", "17 * 23", expected=391))
    print(r.specialist, r.value, r.success)
```

A API completa, com adaptadores de LLM, verificador, timeout e orçamento, está em [API.md](API.md).

## 3. Benchmark (The Intelligence Routing Challenge)

```bash
maestro-bench --help                                  # ou: python -m maestro.benchmark --help
maestro-bench --seeds 10 --extras --out resultados    # experimento completo (≈ 1 min)
maestro-bench --seeds 3 --scenarios drift             # um cenário
maestro-bench --seeds 10 --seed-offset 100            # sementes de validação (para ajustes)
```

Saídas:

* `resultados/RESULTS.md`: tabelas;
* `resultados/results.json`: todas as métricas por semente e a configuração;
* `resultados/summary.json`: agregados.

## 4. Demonstração local no navegador (opcional, experimental)

```bash
python scripts/build_site.py
python scripts/serve_site.py --port 8000
```

Abra http://127.0.0.1:8000/. A demonstração executa o código Python do Maestro dentro do navegador, via Pyodide, que é carregado do CDN jsDelivr e por isso exige internet. Ela não é hospedada publicamente. Os especialistas da demonstração são **simulados** e identificados como tal.
