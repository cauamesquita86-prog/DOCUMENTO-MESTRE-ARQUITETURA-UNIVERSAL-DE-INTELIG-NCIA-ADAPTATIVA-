"""Primeiro contato com o Maestro (sem credenciais, sem rede).

Dois especialistas competem pela mesma tarefa:
  * ``exato``   — ToolSpecialist: solucionador determinístico REAL (sempre correto, barato);
  * ``instavel`` — FunctionSpecialist que erra de propósito 40% das vezes (didático).
O roteador adaptativo aprende qual usar, a memória registra tudo com cadeia de
hash e o resumo mostra métricas reais desta execução.

    python examples/quickstart.py
"""
import random

from maestro import (AdaptiveRouter, Coordinator, ExperienceStore, FunctionSpecialist, Task, ToolSpecialist,
                     summarize)
from maestro.specialists import solve_arith

rng = random.Random(0)


def instavel(task: Task) -> int:
    v = solve_arith(task.payload)
    return v + 1 if rng.random() < 0.4 else v


def main() -> dict:
    especialistas = [
        ToolSpecialist("exato", domains=("math",), cost=0.5),
        FunctionSpecialist("instavel", ("math",), instavel, cost=0.2),
    ]
    tarefas = []
    for i in range(200):
        a, b, c = rng.randint(1, 50), rng.randint(1, 50), rng.randint(1, 9)
        tarefas.append(Task(f"t{i}", "math.arith", f"{a} + {b} * {c}", expected=a + b * c))

    with ExperienceStore(":memory:", namespace="quickstart") as memoria:
        maestro = Coordinator(especialistas, AdaptiveRouter(seed=0), memory=memoria)
        resultados = maestro.run_many(tarefas)
        ultimas = [r.specialist for r in resultados[-50:]]
        resumo = summarize(resultados)
        print(f"tarefas: {resumo['n']}  acurácia: {resumo['accuracy']:.3f}  custo médio: {resumo['cost_per_task']:.3f}")
        print(f"escolhas nas últimas 50 tarefas: exato={ultimas.count('exato')} instavel={ultimas.count('instavel')}")
        print("integridade da memória:", memoria.check_integrity())
        for linha in maestro.router.explain("math.arith", especialistas):
            print(f"  {linha['specialist']:9s} qualidade média={linha['mean_quality']:.2f} incerteza={linha['uncertainty']:.3f}"
                  f" utilidade esperada={linha['expected_utility']:.3f}")
        return {"summary": resumo, "last50": ultimas, "integrity": memoria.check_integrity()}


if __name__ == "__main__":
    main()
