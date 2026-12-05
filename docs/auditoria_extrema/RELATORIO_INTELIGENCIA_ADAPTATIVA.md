# Relatório — inteligência adaptativa e defesa contra feedback comprometido (2026-12-05)

Ambiente: Linux, Python 3.13.18, 4 CPUs; tudo SIMULADO (especialistas e juízes sintéticos do `maestro.benchmark`).
Nenhum juiz ou modelo real foi avaliado.

## 1. Problema reproduzido

A versão anterior do `adaptive_audit` (regra da média: quarentena se a média Beta < 0,7) tinha alarmes falsos com juiz
HONESTO. Reproduzido isoladamente (`scripts/calibrate_verifier_trust.py`, 200 sementes, 1000 auditorias honestas):

| política | FA p=0,80 | FA p=0,85 | FA p=0,90 | FA p=0,95 | inversão (med/p95) | contraditório | rampa lenta |
|---|---|---|---|---|---|---|---|
| média (anterior) | 41,12 | 27,54 | 12,19 | 2,21 | 2/4 | 4/10 | 19/36 |
| média decay 0,95 | 8,06 | 2,66 | 0,61 | 0,23 | 6/8 | 12/23 | 39/56 |
| **posterior c=0,95 d=0,85** | 0,73 | 0,12 | **0,01** | 0,00 | 6/9 | 20/56 | 54/75 |
| posterior c=0,95 d=0,9 | 0,33 | 0,01 | 0,01 | 0,00 | 8/11 | 24/57 | 57/77 |
| posterior c=0,99 d=0,9 | 0,00 | 0,00 | 0,00 | 0,00 | 11/15 | 53/162 | 70/86 |

FA = quarentenas por 1000 auditorias honestas (p = acerto do juiz). Atraso em auditorias; nenhum ataque perdido em 600.
Causa-raiz: a regra da média decide com ~6,7 auditorias efetivas (decay 0,85) — o ruído honesto cruza 0,7 com
frequência. Correção: decidir por EVIDÊNCIA, P(acerto < 0,7 | auditorias) ≥ 0,95 (`VerifierTrust(confidence=…)`,
CDF Beta exata própria, testada contra integração numérica: erro máx. 4e-8).

## 2. Segundo problema encontrado: volume de auditoria por categoria

No benchmark completo a regra posterior zerou os alarmes, mas detectou MUITO mais devagar (mediana 149 passos) e
perdeu ataques (contraditório 6/10, intermitente 4/10). Causa-raiz: evidência por categoria fina (`text.reverse`,
`text.upper`) — ~1 auditoria a cada ~60 passos por categoria. Correção genérica: agregar evidência também no DOMÍNIO
(`pool_domain=True`; hierarquia `dominio.operacao` que o roteador já usa). Depois, grade medida (10 sementes, 6
cenários de feedback):

| política | noisy | missing | advers. | contrad. | interm. | attack_all | FP | FN/40 | atraso med. |
|---|---|---|---|---|---|---|---|---|---|
| média (anterior) | 0,768 | 0,752 | 0,747 | 0,742 | 0,736 | 0,723 | 96 | 0 | 37,5 |
| post .95 r.1 pool | 0,763 | 0,751 | 0,740 | 0,729 | 0,729 | 0,715 | 1 | 8 | 137 |
| post .9 r.1 pool | 0,763 | 0,751 | 0,739 | 0,736 | 0,737 | 0,722 | 1 | 4 | 112 |
| **post .95 r.2 pool** | 0,765 | 0,753 | 0,756 | 0,744 | 0,750 | 0,741 | **0** | 2 | 80,5 |
| post .9 r.2 pool | 0,764 | 0,753 | 0,761 | 0,744 | 0,753 | 0,744 | 5 | 1 | 71 |

Escolhida: `confidence=0.95, rate=0.2, pool_domain=True` (zero alarmes falsos; melhor que a regra anterior em todos os
cenários de ataque). **Custo:** audita 20% das tarefas (antes 10%), já descontado na utilidade (custo 0,5/auditoria).

## 3. Resultado final (10 sementes, média ± IC95; entre parênteses: acerto na janela afetada)

| cenário | rule_based | adaptive_cd | adaptive_audit | cascade | FP | FN | atraso (med/máx) |
|---|---|---|---|---|---|---|---|
| noisy_feedback (honesto) | 0,722 ± 0,008 (0,30) | 0,766 ± 0,008 (0,62) | 0,765 ± 0,007 (0,64) | 0,789 ± 0,006 (0,81) | 0 | – | – |
| missing_feedback (honesto) | 0,722 ± 0,008 | 0,746 ± 0,011 | 0,753 ± 0,013 | 0,749 ± 0,007 | 0 | – | – |
| adversarial_feedback | 0,724 ± 0,009 (0,31) | 0,713 ± 0,009 (0,33) | 0,756 ± 0,010 (0,61) | 0,685 ± 0,006 | 0 | 0 | 94 / 140 |
| contradictory_feedback | 0,721 ± 0,006 | 0,722 ± 0,007 | 0,744 ± 0,014 | 0,730 ± 0,007 | 0 | 2 | 175,5 / 424 |
| intermittent_attack | 0,714 ± 0,011 | 0,719 ± 0,006 | 0,750 ± 0,010 | 0,731 ± 0,010 | 0 | 0 | 85,5 / 128 |
| attack_all_categories | 0,719 ± 0,011 | 0,666 ± 0,018 | 0,741 ± 0,012 | 0,534 ± 0,008 | 0 | 0 | 47 / 93 |
| combined_failures (integrado) | 0,683 ± 0,005 (0,31) | 0,669 ± 0,005 | 0,702 ± 0,006 (0,57) | 0,632 ± 0,007 | 0 | texto 0/10; lógica 9/10 | texto 48–154 |

Testes pareados (permutação exata + Holm):
* adaptive_audit − adaptive_cd: **significativo** em adversarial (+0,043), contradictory (+0,022), intermittent
  (+0,031), attack_all (+0,075), combined (+0,033); não significativo em noisy (−0,001) e missing (+0,006);
  idêntico em stationary.
* adaptive_audit − rule_based: **significativo e positivo** em todos os cenários de feedback (+0,019 a +0,043);
  **perde** em stationary (−0,0036, p_Holm = 0,014): o custo de aprender.

## 4. Resultados negativos (registrados como são)

* **Ataque parcial e tardio não é detectado:** no cenário integrado, a inversão de 50% na lógica a partir do passo
  600 só foi detectada em 1/10 sementes (no passo 893). 300 passos × 20% × ~1/5 das tarefas ≈ 12 auditorias com
  concordância esperada ~0,5 — no limite da evidência exigida.
* **Cascata ainda vence com juiz honesto** (noisy: 0,789 vs 0,765) — usa o juiz para re-tentar, não para aprender.
* **Atacante que conhece o segredo do sorteio** mente só fora das auditorias e nunca é detectado (teste
  `test_attacker_who_knows_the_audit_set_evades_detection_documented_limit`). O segredo é a defesa; vazou, acabou.
* **Dependência da referência:** a defesa assume referência confiável. Uma referência com erro e reduz a concordância
  aparente de um juiz honesto de p para ≈ p(1−e) + (1−p)e; com p=0,9 e e=0,2 → 0,74, perto do limiar 0,7: alarmes
  falsos voltariam. Não há detecção de referência divergente.
* **Juiz recuperado volta a ensinar** após a liberação (P(ruim) < 0,05) — testado; não há período de prova extra.

## 5. Ativação em produção: NÃO ativada

O servidor e a plataforma não instanciam `VerifierTrust`. Critérios antes de ativar: (1) referência real e seu custo
por auditoria definidos; (2) taxa de erro da referência medida (< 5%); (3) segredo do sorteio fora do alcance de quem
opera o juiz; (4) alarmes e quarentenas expostos na observabilidade com responsável; (5) validação com juiz real
(ex.: avaliações humanas amostradas) mostrando FP ≈ 0 e detecção < N tarefas acordado.

## Reprodução

    python scripts/calibrate_verifier_trust.py --seeds 200
    python -c "from maestro import benchmark as B; import json; print(json.dumps(B.run_challenge(range(10), ['noisy_feedback','missing_feedback','adversarial_feedback','contradictory_feedback','intermittent_attack','attack_all_categories','combined_failures','stationary'])['tests'], indent=1))"
