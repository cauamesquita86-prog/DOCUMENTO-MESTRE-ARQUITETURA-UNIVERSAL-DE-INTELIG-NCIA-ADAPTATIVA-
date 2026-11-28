# Modos de execução, equipes e roteamento

## Modos

| Modo | O que acontece |
|---|---|
| Individual | 1 modelo responde |
| Paralelo | a mesma tarefa para 2–6 modelos ao mesmo tempo + comparação automática (sem IA) |
| Sequencial | cada modelo recebe a tarefa e o resultado da etapa anterior (como dado) |
| Revisão cruzada | paralelo; depois cada modelo critica as respostas dos outros |
| Consolidação | paralelo + um consolidador separa CONCORDÂNCIAS, DIVERGÊNCIAS e NÃO VERIFICADO |
| Equipe | executa uma equipe salva (sequencial ou paralela, com papéis e instruções) |
| Automático | o roteador escolhe os modelos (abaixo) e roda individual/paralelo/revisão/consolidação |
| Plano | divisão automática em subtarefas ([WORKFLOWS.md](WORKFLOWS.md#planos)) |

A comparação automática mede **forma** (similaridade e números divergentes), não verdade. Concordância entre modelos
não é tratada como prova.

## Equipes

Marque os modelos no Orquestrador, dê um **papel** a cada um (ex.: "arquiteto", "auditor de segurança"), escolha o
fluxo e salve. Pela API, cada etapa aceita também `instructions` (até 4000 caracteres) e a equipe aceita um
`consolidator`. Exemplos de composição: engenharia (arquiteto → desenvolvedor → auditor → testador), pesquisa
(pesquisador ∥ analista → verificador → consolidador), editorial (planejador → engenheiro narrativo → auditor de
continuidade → editor). Nada é fixo: os papéis são texto seu.

## Roteamento automático

Estratégias: **menor custo**, **menor latência**, **maior qualidade**, **maior confiabilidade**, **equilibrada**
(0,6 qualidade + 0,2 confiabilidade + 0,1 custo + 0,1 latência; escolhida por benchmark, ver
[benchmarks/results/ROUTER.md](../benchmarks/results/ROUTER.md)) ou pesos personalizados pela API.

| Métrica | Fonte | Sem dado |
|---|---|---|
| Qualidade | suas notas 👍/👎 nas respostas | desconhecida → média dos candidatos conhecidos |
| Confiabilidade | chamadas ok / chamadas (Laplace) | idem |
| Custo | médio observado ou estimado com o preço que você cadastrou | idem |
| Latência | média observada | idem |

Todas as métricas são normalizadas entre os candidatos (0 = pior, 1 = melhor) antes da média ponderada.

Restrições (excluem o modelo, com o motivo exibido): conexão não conectada, modelo excluído por você, especialidade
exigida ausente, contexto declarado menor que o pedido, custo estimado acima do limite por execução.
Ao escolher vários modelos, o roteador prefere **provedores diferentes** (respostas mais independentes).
O resultado mostra, para cada escolhido, a pontuação e de onde veio cada métrica. Nenhuma reputação de
fornecedor ou nome de modelo entra na conta.
