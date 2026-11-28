# Guia da demonstração

Duas formas, o mesmo código:

* terminal: `python -m maestro scenario all` (ou um nome: `normal`, `concurrent`, `failure`, `timeout`, `circuit`, `recovery`, `memory`; `--json` para saída estruturada);
* navegador: `python -m maestro serve` e abra <http://127.0.0.1:8000/>.

## O que é real e o que é controlado

| Parte | Natureza |
|---|---|
| Coordinator, roteadores, circuit breaker, memória SQLite, isolamento por processo | **Real**: o mesmo código da biblioteca |
| Especialistas dos 7 cenários | **Determinísticos**: um solucionador exato e variantes que falham **de propósito** (`maestro/faults.py`) |
| Especialistas da seção "Envie uma tarefa" | **Simulados** do benchmark (acertam com probabilidade fixa; custo e latência nominais) + uma ferramenta exata real |
| Modelos de linguagem | **Nenhum**. O Maestro não usa LLM nesta demonstração |
| Adulteração no cenário 7 | **Demonstração controlada**, num banco temporário apagado em seguida |

Todos os tempos mostrados são medidos na hora, na máquina que roda o servidor.

## Cenários

| # | Nome | O que observar | Prova de que é real |
|---|---|---|---|
| 1 | `normal` | análise (utilidade esperada por especialista), decisão do roteador, resultado | PIDs dos processos diferentes do servidor |
| 2 | `concurrent` | 4 processos, 0,3 s cada | tempo de parede ≈ 0,3 s contra soma ≈ 1,2 s; 4 PIDs distintos |
| 3 | `failure` | exceção remota e morte do processo (exit 13) | o núcleo repete com outro especialista; contador `crashes` |
| 4 | `timeout` | laço infinito com prazo de 0,5 s | duração total ≈ 0,5 s; processo travado aparece como encerrado |
| 5 | `circuit` | circuito abre após 2 timeouts | especialista travado recebe só 2 chamadas em 5 tarefas |
| 6 | `recovery` | processo morre e é reiniciado; circuito vai a meio-aberto e fecha | PID muda; `restarts ≥ 1`; circuito termina `closed`. O intervalo de espera do circuito (10 s) é avançado num relógio simulado para a demonstração não demorar |
| 7 | `memory` | gravação, verificação, adulteração externa, detecção, restauração | `first_bad_row` aponta a linha alterada |

Exemplo de saída medida (Linux, 4 CPUs, Python 3.13): `concurrent` → `wall_s 0.303`, `sum_latency_s 1.204`;
`timeout` → `total_s 0.503`. Seus números variam com a máquina.
