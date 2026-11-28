# Hipóteses

Estado: **sustentada** (evidência experimental, no escopo indicado),
**não sustentada**, **em aberto** (sem experimento ainda).

| # | Hipótese | Estado | Evidência / próximo experimento |
|---|---|---|---|
| H1 | Roteamento adaptativo supera regras estáticas quando o desempenho dos especialistas muda ao longo do tempo. | **Sustentada** (ambiente simulado) | Cenário `drift`: +0,049 ± 0,008 de utilidade (pareado, 10 sementes). |
| H2 | Roteamento adaptativo supera regras estáticas bem configuradas em ambiente estacionário. | **Não sustentada** | `stationary`: −0,004 ± 0,003. Custo de exploração. Esperado teoricamente. |
| H3 | O custo de exploração do adaptativo é pequeno quando o ambiente é estacionário. | **Sustentada** (simulado) | Perda < 0,5 p.p. de utilidade em `stationary` e `novel`. |
| H4 | Compartilhamento hierárquico permite lidar com categorias inéditas sem configuração. | **Sustentada apenas para categorias de domínio conhecido**; não diferencia de regras por prefixo. | `novel`: empate com B. Falta testar domínio inédito. |
| H5 | Um núcleo com múltiplos especialistas é mais eficiente que um modelo único generalista. | **Sustentada no ambiente simulado** — mas o resultado decorre diretamente dos perfis escolhidos. | Requer especialistas reais (Fase 2+). |
| H6 | O desconto γ é necessário para adaptação a deriva. | **Sustentada** (simulado) | Sensibilidade: γ = 1,0 tem a menor utilidade em `drift` (0,745 vs 0,766). |
| H7 | O adaptativo recupera falhas melhor que as regras. | **Não sustentada** | `faults`: −0,013 ± 0,007. Ambos reexecutam; o adaptativo explora mais. |
| H8 | Os resultados se mantêm com especialistas baseados em modelos reais. | Em aberto | Integrar ao menos 2 modelos reais e um conjunto de tarefas público. |
| H9 | A memória episódica permite reaquecer o roteador sem perda de desempenho. | Em aberto (funcionalidade testada; benefício não medido) | Experimento: frio vs. reaquecido nos primeiros 100 passos. |
| H10 | Mecanismos causais melhoram decisões em relação a correlações. | Em aberto (Fase 4) | Nenhum componente causal existe ainda. |

Regra do projeto: uma hipótese só muda de estado com um experimento
reproduzível versionado neste repositório.
