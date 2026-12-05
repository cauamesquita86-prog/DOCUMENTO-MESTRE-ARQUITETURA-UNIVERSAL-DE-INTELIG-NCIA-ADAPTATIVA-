# Demonstração B2B reproduzível (2026-12-05)

    python scripts/demo_b2b.py --seeds 3 --out /tmp/demo_b2b.json

Custo zero, sem rede, determinística. **Tudo é simulado:** dados sintéticos, especialistas e juízes sintéticos,
nenhum provedor real, nenhum cliente real.

## O que a demonstração mostra

| item pedido | onde aparece |
|---|---|
| tarefa empresarial (sintética) | Empresa A: backoffice (cálculo, regras, textos); Empresa B: atendimento (respostas a clientes) |
| problema de orquestração | vários especialistas com qualidade/custo/latência diferentes por área, que mudam no tempo |
| seleção e decisão | `exemplo_decisao`: categoria, escolhido e escores de cada candidato |
| adaptação | `eventos.regime_change`, `circuit_open`; primeira ocorrência |
| controle de erros | provedor fora do ar (falha 100% de 450 a 600 na Empresa A): circuito aberto, reencaminhamento |
| juiz comprometido | `verifier_quarantine`: quarentena após o início do ataque (passo ≥ 300) |
| registro de evidências | banco por empresa com cadeia de hash; `cadeia_de_evidencias_integra` |
| isolamento | um banco, um namespace e uma fila por empresa; nada compartilhado |
| observabilidade | métricas Prometheus por empresa (`linhas_prometheus`), latência p50/p95/p99 |
| execução por fila | todas as tarefas passam por `WorkQueue` (`fila_concluida`) |
| resultado mensurável | utilidade e acerto do Maestro × regras fixas por área, mesmas sementes |

## Resultado medido (3 sementes)

| empresa | utilidade Maestro | utilidade regras fixas | ganho médio (mín.) | sementes com ganho | quarentenas | evidência íntegra | fila concluída |
|---|---|---|---|---|---|---|---|
| A — backoffice | 0,7061 | 0,6792 | +0,0269 (+0,0226) | 3/3 | 5, 3, 5 | sim | sim |
| B — atendimento | 0,7586 | 0,7277 | +0,0309 (+0,0233) | 3/3 | 3, 3, 3 | sim | sim |

Exemplo (A, semente 0): acerto 83,0% (Maestro) × 76,3% (regras fixas); 900 tarefas; 3 mudanças de regime, 7 aberturas
de circuito, 5 quarentenas (primeira no passo 346); latência de orquestração p50 0,20 ms, p99 0,77 ms.

## O que o Maestro faz / não faz

* **Faz (medido em simulação):** escolhe e reescolhe especialistas pelo resultado observado; detecta piora, queda e
  juiz mentiroso; registra cada decisão com justificativa e evidência verificável; isola empresas.
* **Não faz / não comprovado:** nenhum ganho com modelos ou clientes reais foi medido; não substitui avaliação humana;
  escala entre máquinas não implementada; provedores reais validados só no erro de autenticação.
* **Contra o quê o ganho é medido:** regras fixas "melhor especialista por área" escolhidas com conhecimento inicial.
  Não há comparação com produtos concorrentes.

## Estrutura multiempresa

Por empresa: `ExperienceStore(namespace=empresa, max_episodes=…)`, `WorkQueue` própria, `Metrics()` próprio,
política (`AUDIT_PARAMS`, roster) configurável. A plataforma (`platform/`) já isola usuários com cofre e orçamento
próprios. Políticas por empresa em arquivo de configuração: não implementado (próximo passo).
