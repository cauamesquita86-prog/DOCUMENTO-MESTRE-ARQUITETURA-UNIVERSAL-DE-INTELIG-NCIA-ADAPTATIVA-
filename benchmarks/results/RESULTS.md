# Resultados — The Intelligence Routing Challenge

Gerado automaticamente por `python -m maestro.benchmark` (maestro 0.1.0, Python 3.13.18, 10 sementes: 0..9).

Valores: média ± meia-largura do IC 95% (t de Student) entre sementes. Utilidade = acurácia − 0.05·custo − 0.1·latência.

**Atenção:** os especialistas são simulados (solucionadores corretos + ruído calibrado). Estes números medem algoritmos de roteamento sob condições controladas, não a inteligência de modelos reais.

## Cenário `stationary`

Distribuição fixa de tarefas; perfis dos especialistas não mudam.

### overall

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.802 ± 0.010 | 3.000 ± 0.000 | 0.821 ± 0.005 | 0.569 ± 0.011 | 0.000 ± 0.000 | 0.4 ± 0.1 |
| rule_based | 0.962 ± 0.007 | 0.959 ± 0.002 | 0.196 ± 0.002 | 0.894 ± 0.007 | 0.000 ± 0.000 | 0.8 ± 0.1 |
| adaptive | 0.961 ± 0.007 | 0.991 ± 0.014 | 0.206 ± 0.004 | 0.891 ± 0.007 | 0.000 ± 0.000 | 8.1 ± 0.6 |
| oracle | 0.962 ± 0.007 | 0.959 ± 0.002 | 0.196 ± 0.002 | 0.894 ± 0.007 | 0.000 ± 0.000 | 1.4 ± 0.1 |

Diferença pareada (adaptive − rule_based), geral: accuracy -0.001 ± 0.002, cost_per_task 0.032 ± 0.015, mean_latency 0.010 ± 0.005, utility -0.004 ± 0.003

## Cenário `drift`

No passo 300 o text_expert sofre regressão (acerto 0.95 -> 0.30).

### overall

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.792 ± 0.007 | 3.000 ± 0.000 | 0.825 ± 0.004 | 0.559 ± 0.007 | 0.000 ± 0.000 | 0.4 ± 0.0 |
| rule_based | 0.785 ± 0.009 | 0.960 ± 0.002 | 0.197 ± 0.002 | 0.718 ± 0.009 | 0.000 ± 0.000 | 0.6 ± 0.0 |
| adaptive | 0.861 ± 0.011 | 1.295 ± 0.032 | 0.300 ± 0.011 | 0.766 ± 0.010 | 0.000 ± 0.000 | 6.1 ± 0.1 |
| oracle | 0.914 ± 0.006 | 1.490 ± 0.018 | 0.361 ± 0.007 | 0.803 ± 0.007 | 0.000 ± 0.000 | 1.6 ± 0.3 |

### pre_drift

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.793 ± 0.013 | 3.000 ± 0.000 | 0.824 ± 0.005 | 0.560 ± 0.014 | 0.000 ± 0.000 | 0.4 ± 0.0 |
| rule_based | 0.960 ± 0.006 | 0.960 ± 0.003 | 0.197 ± 0.002 | 0.893 ± 0.006 | 0.000 ± 0.000 | 0.6 ± 0.0 |
| adaptive | 0.956 ± 0.007 | 0.995 ± 0.019 | 0.207 ± 0.006 | 0.886 ± 0.008 | 0.000 ± 0.000 | 6.0 ± 0.1 |
| oracle | 0.960 ± 0.006 | 0.960 ± 0.003 | 0.197 ± 0.002 | 0.893 ± 0.006 | 0.000 ± 0.000 | 1.6 ± 0.3 |

### post_drift

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.791 ± 0.008 | 3.000 ± 0.000 | 0.825 ± 0.006 | 0.558 ± 0.008 | 0.000 ± 0.000 | 0.4 ± 0.0 |
| rule_based | 0.698 ± 0.012 | 0.961 ± 0.002 | 0.197 ± 0.002 | 0.630 ± 0.012 | 0.000 ± 0.000 | 0.6 ± 0.0 |
| adaptive | 0.814 ± 0.014 | 1.445 ± 0.047 | 0.346 ± 0.016 | 0.707 ± 0.012 | 0.000 ± 0.000 | 6.2 ± 0.1 |
| oracle | 0.890 ± 0.008 | 1.756 ± 0.026 | 0.443 ± 0.010 | 0.758 ± 0.009 | 0.000 ± 0.000 | 1.6 ± 0.3 |

### post_drift_affected

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.779 ± 0.015 | 3.000 ± 0.000 | 0.825 ± 0.012 | 0.546 ± 0.015 | 0.000 ± 0.000 | 0.3 ± 0.0 |
| rule_based | 0.294 ± 0.020 | 1.000 ± 0.000 | 0.206 ± 0.004 | 0.224 ± 0.020 | 0.000 ± 0.000 | 0.6 ± 0.0 |
| adaptive | 0.586 ± 0.028 | 2.220 ± 0.118 | 0.581 ± 0.038 | 0.417 ± 0.019 | 0.000 ± 0.000 | 6.2 ± 0.1 |
| oracle | 0.779 ± 0.015 | 3.000 ± 0.000 | 0.825 ± 0.012 | 0.546 ± 0.015 | 0.000 ± 0.000 | 1.6 ± 0.3 |

Diferença pareada (adaptive − rule_based), geral: accuracy 0.076 ± 0.010, cost_per_task 0.335 ± 0.030, mean_latency 0.103 ± 0.010, utility 0.049 ± 0.008

## Cenário `novel`

A partir do passo 400 surge uma categoria inédita (text.vowels).

### overall

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.806 ± 0.013 | 3.000 ± 0.000 | 0.826 ± 0.004 | 0.573 ± 0.013 | 0.000 ± 0.000 | 0.4 ± 0.0 |
| rule_based | 0.961 ± 0.007 | 0.961 ± 0.002 | 0.195 ± 0.001 | 0.893 ± 0.007 | 0.000 ± 0.000 | 0.8 ± 0.1 |
| adaptive | 0.958 ± 0.007 | 0.985 ± 0.010 | 0.203 ± 0.003 | 0.889 ± 0.007 | 0.000 ± 0.000 | 9.4 ± 1.1 |
| oracle | 0.961 ± 0.007 | 0.961 ± 0.002 | 0.195 ± 0.001 | 0.893 ± 0.007 | 0.000 ± 0.000 | 1.6 ± 0.1 |

### novel_only

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.793 ± 0.057 | 3.000 ± 0.000 | 0.818 ± 0.027 | 0.561 ± 0.059 | 0.000 ± 0.000 | 0.3 ± 0.0 |
| rule_based | 0.956 ± 0.020 | 1.000 ± 0.000 | 0.207 ± 0.005 | 0.885 ± 0.020 | 0.000 ± 0.000 | 0.8 ± 0.1 |
| adaptive | 0.956 ± 0.020 | 1.005 ± 0.011 | 0.208 ± 0.005 | 0.885 ± 0.019 | 0.000 ± 0.000 | 9.7 ± 1.8 |
| oracle | 0.956 ± 0.020 | 1.000 ± 0.000 | 0.207 ± 0.005 | 0.885 ± 0.020 | 0.000 ± 0.000 | 1.5 ± 0.1 |

Diferença pareada (adaptive − rule_based), geral: accuracy -0.003 ± 0.001, cost_per_task 0.024 ± 0.010, mean_latency 0.008 ± 0.003, utility -0.004 ± 0.002

## Cenário `faults`

Cada chamada tem 10% de falha (exceção); até 2 tentativas por tarefa.

### overall

| estratégia | accuracy | cost_per_task | mean_latency | utility | error_rate | routing_overhead_us |
|---|---|---|---|---|---|---|
| single_model | 0.794 ± 0.015 | 3.298 ± 0.021 | 0.907 ± 0.008 | 0.538 ± 0.017 | 0.008 ± 0.002 | 0.4 ± 0.0 |
| rule_based | 0.943 ± 0.007 | 1.247 ± 0.026 | 0.274 ± 0.007 | 0.853 ± 0.007 | 0.009 ± 0.002 | 0.9 ± 0.1 |
| adaptive | 0.937 ± 0.010 | 1.332 ± 0.049 | 0.300 ± 0.015 | 0.840 ± 0.012 | 0.009 ± 0.002 | 9.4 ± 0.8 |
| oracle | 0.943 ± 0.007 | 1.247 ± 0.026 | 0.274 ± 0.007 | 0.853 ± 0.007 | 0.009 ± 0.002 | 2.4 ± 0.3 |

Diferença pareada (adaptive − rule_based), geral: accuracy -0.006 ± 0.005, cost_per_task 0.085 ± 0.037, mean_latency 0.026 ± 0.012, utility -0.013 ± 0.007

## Sensibilidade: fator de desconto γ do roteador adaptativo

γ = 0.98 é o padrão escolhido a priori; esta tabela não foi usada para ajustá-lo.

### `stationary`

| γ | accuracy | cost_per_task | utility |
|---|---|---|---|
| 0.9 | 0.959 ± 0.006 | 1.011 ± 0.017 | 0.887 ± 0.006 |
| 0.95 | 0.961 ± 0.007 | 0.990 ± 0.008 | 0.890 ± 0.007 |
| 0.98 | 0.961 ± 0.007 | 0.991 ± 0.014 | 0.891 ± 0.007 |
| 1.0 | 0.961 ± 0.007 | 0.986 ± 0.013 | 0.891 ± 0.007 |

### `drift`

| γ | accuracy | cost_per_task | utility |
|---|---|---|---|
| 0.9 | 0.874 ± 0.007 | 1.377 ± 0.020 | 0.772 ± 0.008 |
| 0.95 | 0.875 ± 0.008 | 1.354 ± 0.027 | 0.776 ± 0.008 |
| 0.98 | 0.861 ± 0.011 | 1.295 ± 0.032 | 0.766 ± 0.010 |
| 1.0 | 0.827 ± 0.016 | 1.138 ± 0.062 | 0.745 ± 0.012 |

