# adaptive_audit — ataques parciais, tardios e adaptativos (2026-12-05)

Tudo SIMULADO (`maestro.benchmark`, especialistas e juízes sintéticos). Python 3.13, 4 CPUs. 10 sementes (0–9) no
benchmark; 100 sementes no fluxo sintético isolado. Nenhum juiz real avaliado. Não ativado em produção.

## Causa-raiz do problema herdado (ataque parcial tardio detectado em 1/10)

A confiança Beta com esquecimento `decay=0,85` decide com ≈ 1/(1−0,85) ≈ 6,7 auditorias efetivas. Um juiz que mente
em ~50% de uma área com poucas tarefas gera ~12 auditorias na janela — evidência insuficiente para
P(acerto < 0,7) ≥ 0,95. Duas correções genéricas, sem conhecer o ataque:

1. **CUSUM de Bernoulli** por chave (categoria e domínio): soma, sem esquecimento e com piso 0, a razão de
   verossimilhança "juiz com acerto 0,55" × "juiz com acerto 0,85"; quarentena quando passa de `cusum_h`. Não
   "esquece" um ataque que começou tarde nem um que é parcial.
2. **Auditoria sob suspeita** (`suspect_frac`): CUSUM acima de metade do limiar multiplica a taxa de auditoria por
   `boost` naquela área — mais evidência exatamente onde há dúvida (amostragem sequencial), sem custo em ambiente
   honesto.

## Fluxo sintético isolado (`python scripts/calibrate_verifier_trust.py --seeds 100`)

Alarmes falsos = quarentenas por 1000 auditorias honestas; atraso = auditorias até a quarentena (mediana/p95,
perdidos em 600), ataque iniciado após 2000 auditorias honestas.

| política | FA p=0,8 | FA p=0,85 | FA p=0,9 | inversão | contraditório | rampa | parcial 40% | alternante | mimético 0,72 |
|---|---|---|---|---|---|---|---|---|---|
| média (antiga) | 41,16 | 27,99 | 12,90 | 2/4 | 4/11 | 20/35 | 5/14 | 22/24 | 8/27 |
| posterior 0,95 (anterior) | 0,75 | 0,17 | 0,02 | 6/9 | 18/43 | 57/73 | 30/76 | 26/30 | 159/490 (6 perdidos) |
| + CUSUM h=4 | 5,77 | 2,16 | 0,31 | 4/7 | 10/22 | 38/57 | 14/34 | 24/27 | 31/106 |
| **+ CUSUM h=6 (adotado)** | 1,69 | 0,30 | **0,02** | 6/8 | 15/33 | 48/65 | 22/44 | 26/29 | **70/248 (0 perdidos)** |
| + CUSUM h=8 | 0,98 | 0,18 | 0,02 | 6/9 | 18/39 | 54/69 | 27/59 | 26/30 | 98/417 (1) |

Custo honesto: com juiz de 80% de acerto (abaixo do usual) os alarmes falsos sobem de 0,75 para 1,69/1000.

## Benchmark completo (10 sementes; FP = quarentenas fora do ataque; FN = sementes sem detecção)

| política | noisy | missing | advers. | contrad. | interm. | attack_all | combined | FP | FN | lógica tardia detectada | atraso texto (med.) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| posterior (anterior) | 0,765 | 0,753 | 0,756 | 0,744 | 0,750 | 0,741 | 0,702 | 0 | 2 contrad. + 9 lógica | 1/10 | 94 (advers.) |
| + CUSUM h=6 | 0,765 | 0,753 | 0,757 | 0,748 | 0,751 | 0,742 | 0,702 | 0 | 8 lógica | 2/10 | 79,5 |
| **+ CUSUM h=6 + suspeita 0,5 (adotado)** | 0,765 | 0,753 | **0,762** | **0,758** | **0,755** | **0,744** | **0,709** | **0** | 3 lógica | **7/10** | **47,5** |
| + CUSUM h=6 + suspeita 0,3 | 0,765 | 0,753 | 0,762 | 0,758 | 0,757 | 0,745 | 0,711 | **1** | 2 lógica | 8/10 | 40,5 |

Atrasos (passos, mediana/máx) com a política adotada: adversarial 47,5/81; contraditório 144/337; intermitente
52,5/106; attack_all 29/59; combinado texto 49/81, lógica 129/189.

Testes pareados (permutação exata + Holm), política adotada:
* adaptive_audit − adaptive_cd: +0,049 (advers.), +0,036 (contrad.), +0,036 (interm.), +0,079 (attack_all), +0,040
  (combinado), todos p_Holm = 0,0156; noisy −0,0007 e missing +0,006 não significativos; stationary idêntico.
* adaptive_audit − rule_based: positivo e significativo em todos os 7 cenários de feedback (+0,026 a +0,043);
  **perde** em stationary (−0,0036, p_Holm = 0,0156) — custo de aprender, inalterado.

## Atacante que conhece a política (`tests/test_feedback_trust.py`)

* Conhece o segredo do sorteio: mente só fora das auditorias e não é detectado (limite do método; o segredo é a
  defesa).
* Não conhece o sorteio, mas conhece os limiares: concordância 0,88 (mente ~2% a mais que um juiz honesto de 0,9)
  gera ≈ 0,1 quarentena por 3000 auditorias — indistinguível de ruído; com 0,65 é detectado em < 400 auditorias.
  Medido (20 sementes, 3000 auditorias): 0,80 → 5,35; 0,82 → 2,3; 0,85 → 0,8; 0,88 → 0,1 quarentenas.
  **Dano máximo não detectável: alguns pontos percentuais de vereditos falsos.**
* Juiz alternante (blocos de 20 honestos/20 invertidos) é detectado.

## Critérios para ativar em produção (não ativado)

1. referência real (humana ou ferramenta exata) com custo por auditoria definido e taxa de erro < 5% medida;
2. segredo do sorteio fora do alcance de quem opera o juiz;
3. métricas `maestro_events_total{type="verifier_quarantine"}` com alarme e responsável (já exportadas);
4. piloto com juiz real mostrando FP ≈ 0 e detecção dentro do prazo acordado;
5. reversível: `verifier_trust=None` desliga (padrão atual).

## Reprodução

    python scripts/calibrate_verifier_trust.py --seeds 100
    python -c "from maestro import benchmark as B; import json; print(json.dumps(B.run_challenge(range(10), ['noisy_feedback','missing_feedback','adversarial_feedback','contradictory_feedback','intermittent_attack','attack_all_categories','combined_failures','stationary'])['tests'], indent=1))"
