# API e instalação

## Instalação

Requer Python ≥ 3.10. Sem dependências de execução.

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest                                            # testes unitários, de integração e de sistema
python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results
python scripts/build_site.py && python scripts/serve_site.py   # site em http://127.0.0.1:8000
```

## Conceitos

| Tipo | Papel |
|---|---|
| `Task(id, category, payload, expected=None, metadata={})` | Tarefa. `category = "dominio.operacao"`. `metadata` aceita `max_cost` e `max_latency`. |
| `Specialist` | Interface: `solve(task, attempt) -> SpecialistOutput(value, cost, latency)`; `describe()`; `available()`. Campo `kind`: `simulated`, `tool`, `llm` ou `function`. |
| `Router` | `select(task, candidates) -> (nome, scores)`, `update(...)`, `state_dict()` e `load_state_dict()`. |
| `Coordinator` | Núcleo: candidatos, roteamento, execução isolada, avaliação, aprendizado, memória e eventos. |
| `ExperienceStore` | Memória SQLite: episódios, eventos, snapshots, auditoria de políticas. |
| `PolicyGate` | Validação antes de promover uma política; rollback. |
| `KnowledgeBase` | Afirmações com estado epistêmico. |

## Exemplo: ferramentas exatas e um LLM

```python
from maestro import AdaptiveRouter, Coordinator, ExperienceStore, Task, ToolSpecialist
from maestro.adapters import AnthropicBackend, LLMSpecialist, OpenAICompatibleBackend

llm = LLMSpecialist("llm_local", ("math", "logic"),
                    OpenAICompatibleBackend(model="seu-modelo", base_url="http://localhost:8080/v1", api_key_env=None),
                    timeout=20)
exato = ToolSpecialist()                       # solucionador determinístico real
verificar = lambda t, v: float(exato.solve(t).value == v)   # verificador de produção

with ExperienceStore("maestro.sqlite3", namespace="minha-app") as mem:
    maestro = Coordinator([llm, exato], AdaptiveRouter(change_detection=True), memory=mem,
                          max_attempts=2, retry_on="verifier", verifier=verificar,
                          learn_from="verifier", default_timeout=30, budget=100.0)
    out = maestro.run(Task("t1", "math.arith", "17 * 23"))
    print(out.specialist, out.value, out.success, out.error_kind)
    print(mem.check_integrity())
```

Credenciais são lidas de variáveis de ambiente (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY` ou a que for passada em `api_key_env`) no momento da chamada. Nunca são registradas.

## Especialista isolado em processo

```python
from maestro import AdaptiveRouter, Coordinator, IsolatedSpecialist, Task

if __name__ == "__main__":                       # obrigatório no Windows/macOS (spawn)
    with IsolatedSpecialist("meu_pacote.especialistas:criar", timeout=5, grace=1,
                            memory_limit_mb=512, max_restarts=3) as esp:
        nucleo = Coordinator([esp], AdaptiveRouter())
        print(nucleo.run(Task("t1", "math.arith", "2 + 2", 4)))
        print(esp.status())                      # pid, chamadas, timeouts, quedas, reinícios
```

`"modulo:funcao"` deve devolver um `Specialist`. Tarefas e resultados atravessam o processo em JSON.

Garantias e custos estão em [`isolation.py`](../src/maestro/isolation.py) e na [auditoria](AUDITORIA_ENGENHARIA.md).

## Políticas de tentativa e aprendizado

| Parâmetro | Valores | Uso |
|---|---|---|
| `retry_on` | `error` (padrão) | Nova tentativa só em falha técnica |
| | `verifier` | Também quando o verificador rejeita a resposta |
| | `failure` | Usa o gabarito; **só para experimentos offline** |
| `learn_from` | `evaluator` | Aprende com o gabarito (benchmark) |
| | `verifier` | Aprende com o verificador (produção) |

## Classificação de erros (`Outcome.error_kind`)

`timeout`, `error` (exceção), `invalid_input`, `unsupported`, `budget`, `no_candidate`, `router_declined`. Só `timeout` e `error` contam para o circuit breaker. Resposta errada não é erro técnico.

## API da demonstração (`maestro.demo`)

Funções JSON chamadas pelo site via `call(nome, json)`: `catalog()`, `run_experiment(scenario, strategies, seed, n_tasks)`, `run_single(category, payload_text, seed, warmup)` e `policy_demo(seed)`. Todas validam e limitam a entrada.
