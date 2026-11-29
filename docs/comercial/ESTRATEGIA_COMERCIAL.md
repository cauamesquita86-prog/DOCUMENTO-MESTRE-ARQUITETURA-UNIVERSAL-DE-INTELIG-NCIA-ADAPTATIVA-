# Estratégia comercial — primeiros clientes

**Premissas honestas:** não há clientes, contratos, depoimentos nem validação com IA real ainda. Nada aqui supõe que
alguém pagará: cada etapa existe para **testar demanda antes de investir**. Distribuição: software local pelo GitHub,
sem SaaS. Licença: decisão pendente — esta estratégia assume a opção recomendada em [LICENCA.md](../LICENCA.md)
(uso não comercial livre + licença comercial paga); se outra for escolhida, revise a seção "Fontes de receita".

## 1. Perfil dos clientes potenciais (hipóteses a testar)

| Segmento | Por que pode precisar | Quem decide | Sinal de que a hipótese é verdadeira |
|---|---|---|---|
| Software houses e consultorias de TI (10–200 pessoas) | já pagam 2+ provedores de IA; querem comparar e controlar custo sem mandar dados a mais um SaaS | CTO / líder técnico | têm chaves de API próprias e gasto mensal de IA conhecido |
| Equipes de dados/IA em empresas médias | precisam escolher modelo por tarefa com evidência própria | head de dados | pedem benchmark com dados internos |
| Escritórios (jurídico, contábil) que revisam documentos com IA | segunda opinião de outro modelo + divergências explícitas + aprovação humana | sócio / gestor | já usam IA e se preocupam com erro e sigilo |
| Integradores e revendedores de IA | precisam de uma camada local multiprovedor para entregar a clientes | dono | perguntam por licença de redistribuição |

## 2. Problemas que o MAESTRO resolve (com evidência atual)

| Problema | Funcionalidade | Evidência hoje |
|---|---|---|
| Comparar IAs exige copiar e colar entre abas | paralelo + comparação automática | testes e demo (SIMULADO) |
| Uma IA erra sem ninguém perceber | consolidação que preserva divergências; revisão cruzada | benchmark simulado: +4 pontos de acerto a 2,3× o custo |
| Custo de IA invisível | custo por execução, limites que recusam antes de gastar | testes (simulador) |
| Dependência de um provedor | 5 provedores; falha de um não derruba os outros | cenário G (simulador) |
| Sigilo / não querer mais um SaaS | roda local, chaves cifradas, sem telemetria | revisão de segurança |
| Fluxos com aprovação humana | workflows retomáveis | testes (sobrevive a reinício) |

O que **não** prometer: que o roteamento automático escolhe melhor que um especialista humano (o benchmark diz o
contrário no caso geral) ou qualquer ganho de qualidade com IA real antes do benchmark real.

## 3. Proposta de valor (frase para teste)

"Use as IAs que você já paga, juntas, no seu computador: veja onde elas discordam, saiba quanto custou cada tarefa e
nunca dependa de um único provedor — sem entregar suas chaves ou seus dados a mais ninguém."

## 4. Diferenciais competitivos (verificáveis)

Local e BYOK (sem intermediário); custos honestos (desconhecido ≠ zero); divergência como informação; roteamento que
explica a origem de cada dado; engenharia auditável (≈ 920 testes, mutação, CI em 3 sistemas). Concorrentes a
mapear antes de qualquer reunião (não analisados aqui por falta de verificação atual): gateways de IA hospedados,
interfaces de chat multimodelo de código aberto, ferramentas de avaliação de LLM.

## 5. Estrutura de piloto pago (proposta)

| Item | Proposta |
|---|---|
| Duração | 4 semanas |
| Escopo | instalação em até 5 máquinas, configuração de 2–3 provedores do cliente, 1–2 workflows do processo real do cliente, benchmark real com tarefas do cliente (protocolo de [BENCHMARK_MODOS.md](../BENCHMARK_MODOS.md)) |
| Entregáveis | relatório de benchmark com dados do cliente; recomendação de qual modelo/modo usar por tipo de tarefa; workflows configurados; treinamento de 2 h |
| Critérios de sucesso | definidos por escrito ANTES (ex.: reduzir custo de IA em X% mantendo acerto, ou detectar Y% de erros com consolidação) |
| Preço | **a definir após 2–3 pilotos gratuitos ou de custo simbólico**; registrar horas reais para precificar |
| Saída | se os critérios não forem atingidos, o cliente não segue para contrato recorrente |
| Pré-requisitos do nosso lado | licença decidida; validação real com 2+ provedores; contrato de piloto revisado por advogado ([REQUISITOS_PILOTO.md](REQUISITOS_PILOTO.md)) |

## 6. Contratos recorrentes possíveis

1. **Licença comercial anual** por organização ou por número de usuários (exige a licença escolhida).
2. **Suporte e manutenção**: atualizações dos adaptadores quando provedores mudam APIs/preços (risco real e recorrente
   — é o argumento mais forte para contrato contínuo), canal de suporte, correções.
3. **Workflows sob medida**: pacote mensal de horas para criar/ajustar fluxos.
4. **Benchmark periódico**: reavaliação trimestral de modelos com tarefas do cliente (os modelos mudam a cada poucos meses).

## 7. Custos de implantação e manutenção (do nosso lado, estimativas a validar)

| Item | Natureza do custo | Como medir |
|---|---|---|
| Instalação e configuração | horas por máquina/cliente | registrar nos pilotos |
| Workflows do cliente | horas por fluxo | registrar nos pilotos |
| Manutenção dos 5 adaptadores | horas por mês (mudanças de API, modelos, preços) | acompanhar por 3 meses |
| Chamadas de IA durante o piloto | pagas pelo **cliente** (BYOK) | — |
| Jurídico (licença, contrato de piloto, termos) | custo fixo inicial | orçamento com advogado |
| Infraestrutura | praticamente nula (software local; GitHub) | — |

## 8. Riscos

| Risco | Tipo | Mitigação |
|---|---|---|
| Ninguém pagar | comercial | pilotos de baixo custo antes de investir; perguntar disposição a pagar nas avaliações |
| Provedores mudarem API/termos/preços | técnico/comercial | contrato de manutenção; testes contra simulador + validação real periódica |
| Concorrentes gratuitos ou de grandes empresas | comercial | focar em nicho local/sigilo/custo; não competir em amplitude |
| Responsabilidade por erros de IA do cliente | jurídico | contrato deixando claro que o MAESTRO orquestra e não garante respostas; aprovação humana nos fluxos |
| Titularidade de código gerado com IA | jurídico | parecer de advogado antes de licenciar |
| Dados pessoais nas tarefas (LGPD) | jurídico | dados ficam na máquina do cliente; o cliente é o controlador perante cada provedor |
| Dependência de uma pessoa | operacional | documentação, testes e CI já existentes |

## 9. Caminho que preserva PI e controle

Licença com uso comercial pago → pilotos com contrato → licença comercial + manutenção. Evitar: ceder código-fonte
com direitos de redistribuição, exclusividades amplas e desenvolvimento sob medida que transfira a PI do núcleo ao
cliente (customizações do cliente podem ser dele; o núcleo, não).

## 10. Relação com o financiamento de outros projetos

Receita só deve ser planejada depois do primeiro piloto pago concluído. Até lá, trate o MAESTRO como ativo de
reputação técnica e funil para serviços; não comprometa outros projetos (como o TRADW) com receita ainda não validada.
