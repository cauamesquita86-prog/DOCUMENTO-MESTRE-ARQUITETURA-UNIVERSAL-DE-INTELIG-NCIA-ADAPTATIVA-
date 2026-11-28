# Maestro — Núcleo de Coordenação Adaptativa

> Prova de conceito da *Arquitetura Universal de Inteligência Adaptativa*.
> Princípio orientador: **construir, medir, validar, aperfeiçoar e evoluir.**

Maestro é um núcleo coordenador que recebe tarefas, identifica quais
especialistas são capazes de resolvê-las, escolhe um deles com base em
desempenho observado, custo e latência, avalia o resultado, aprende com a
experiência e registra cada decisão para auditoria.

Esta versão (0.1.0) cobre as **Fases 1 e 2** do [documento-mestre](docs/DOCUMENTO_MESTRE.md)
e uma primeira parte da Fase 3 (memória persistente e reversibilidade).
É uma base de engenharia, **não** um sistema de IA de uso geral.

---

## Estado real do projeto

A documentação diferencia o que existe do que é intenção (seção 8 do documento-mestre).

| Componente | Implementado | Testado | Demonstrado experimentalmente | Observações |
|---|:-:|:-:|:-:|---|
| Interface padronizada de especialistas | ✅ | ✅ | — | `Specialist`, `SimulatedSpecialist`, `FunctionSpecialist` |
| Registro / remoção / substituição de especialistas | ✅ | ✅ | — | sem reinicializar o núcleo |
| Roteador A — modelo único | ✅ | ✅ | ✅ | `FixedRouter` |
| Roteador B — regras estáticas | ✅ | ✅ | ✅ | `RuleBasedRouter` |
| Roteador C — maestro adaptativo | ✅ | ✅ | ✅ parcial | vence **apenas** sob deriva; ver resultados |
| Isolamento de falhas e nova tentativa | ✅ | ✅ | ✅ | só exceções disparam nova tentativa por padrão |
| Limite de orçamento de custo | ✅ | ✅ | — | |
| Avaliação contínua e métricas | ✅ | ✅ | ✅ | acurácia, custo, latência, p95, erros, recuperação, utilidade |
| Log de auditoria (JSONL) | ✅ | ✅ | — | cada decisão com os scores de todos os candidatos |
| Memória episódica persistente (SQLite) | ✅ | ✅ | — | armazenar ≠ aprender; ver [arquitetura](docs/ARQUITETURA.md) |
| Snapshots de política e *rollback* | ✅ | ✅ | — | validação ainda é manual (`mark_validated`) |
| Benchmark *Intelligence Routing Challenge* | ✅ | ✅ | ✅ | 4 cenários, 10 sementes, IC 95% |
| Especialistas baseados em modelos reais (LLMs etc.) | ❌ | — | — | planejado (Fase 2+) |
| Decomposição de problemas / interpretação de objetivos | ❌ | — | — | planejado |
| Esquecimento catastrófico (medição) | ❌ | — | — | Fase 3 |
| Grafos de conhecimento e raciocínio causal | ❌ | — | — | Fase 4 — apenas hipótese |
| Execução assíncrona / paralela | ❌ | — | — | Fase 5 |
| Demonstração interativa pública | ❌ | — | — | Fase 6 |

**Importante:** os especialistas atuais são **simulados** — solucionadores
determinísticos corretos com ruído calibrado (taxa de acerto, falhas, custo,
latência). Eles servem para medir algoritmos de roteamento sob condições
controladas e reprodutíveis. Nenhum resultado aqui deve ser lido como
evidência sobre modelos de IA reais.

---

## Resultados atuais (resumo)

Gerados por `python -m maestro.benchmark --seeds 10 --ablation --out benchmarks/results`.
Tabelas completas em [`benchmarks/results/RESULTS.md`](benchmarks/results/RESULTS.md).
Utilidade por tarefa: `U = acerto − 0,05·custo − 0,1·latência`. Média ± IC 95% (10 sementes).

| Cenário | A. modelo único | B. regras | C. adaptativo | Oráculo (limite) | C − B (pareado) |
|---|---|---|---|---|---|
| estacionário | 0,569 | **0,894** | 0,891 | 0,894 | −0,004 ± 0,003 |
| deriva (especialista degrada) | 0,559 | 0,718 | **0,766** | 0,803 | **+0,049 ± 0,008** |
| categoria inédita | 0,573 | **0,893** | 0,889 | 0,893 | −0,004 ± 0,002 |
| falhas (10%, 2 tentativas) | 0,538 | **0,853** | 0,840 | 0,853 | −0,013 ± 0,007 |

Leitura honesta:

* O roteador por regras foi configurado com o **melhor mapeamento verdadeiro inicial**.
  Quando o mundo não muda, ele é ótimo por construção, e o adaptativo paga um
  pequeno custo de exploração (estatisticamente significativo, mas pequeno).
* Quando um especialista degrada, as regras continuam enviando tarefas a ele;
  o adaptativo detecta e redireciona, recuperando ~56% da distância entre as regras e o oráculo.
* No cenário de categoria inédita, regras por prefixo de domínio já resolvem;
  o compartilhamento hierárquico do adaptativo apenas empata.
* Ambas as estratégias multi-especialista superam amplamente o modelo único
  generalista neste ambiente, principalmente por custo.

Ou seja: **a hipótese "o maestro adaptativo é melhor" não está comprovada em
geral**. O que os dados sustentam, neste ambiente simulado, é: *roteamento
adaptativo supera regras estáticas quando o desempenho dos especialistas muda
ao longo do tempo, e custa pouco quando não muda.*

---

## Instalação e uso

Requer Python ≥ 3.10. Sem dependências de execução.

```bash
pip install -e ".[dev]"
pytest                                   # testes automatizados
python -m maestro.benchmark --seeds 10 --ablation --out benchmarks/results
```

Exemplo mínimo:

```python
from maestro import AdaptiveRouter, Coordinator, ExperienceStore, FunctionSpecialist, Task

especialistas = [
    FunctionSpecialist("soma", ("math",), lambda t: sum(t.payload), cost=0.5),
    FunctionSpecialist("geral", ("*",), lambda t: sum(t.payload), cost=3.0),
]
with ExperienceStore("memoria.sqlite3") as memoria:
    maestro = Coordinator(especialistas, AdaptiveRouter(), memory=memoria, max_attempts=2)
    resultado = maestro.run(Task("t1", "math.sum", [1, 2, 3], expected=6))
    print(resultado.specialist, resultado.success, resultado.cost)
    memoria.save_snapshot(maestro.router, note="após primeira execução")
```

---

## Documentação

* [Documento-mestre](docs/DOCUMENTO_MESTRE.md) — visão, pilares e diretrizes.
* [Arquitetura](docs/ARQUITETURA.md) — componentes, fluxo de execução, mapeamento para os 5 pilares.
* [Modelos matemáticos](docs/MODELOS_MATEMATICOS.md) — função de seleção, desconto, compartilhamento hierárquico, métricas.
* [Metodologia do benchmark](docs/BENCHMARK.md) — cenários, controles, limitações.
* [Hipóteses](docs/HIPOTESES.md) — o que está comprovado, refutado ou em aberto.
* [Trabalhos relacionados](docs/TRABALHOS_RELACIONADOS.md) — o que já existe e onde pode estar a contribuição.
* [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Segurança](SECURITY.md) · [Contribuindo](CONTRIBUTING.md)

## Licença

**Ainda não definida.** O documento-mestre pede que a licença seja escolhida
conscientemente, considerando a futura exploração comercial. As opções e
suas consequências estão em [docs/LICENCA.md](docs/LICENCA.md). Até a decisão,
todos os direitos estão reservados ao autor.
