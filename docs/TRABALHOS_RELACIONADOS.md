# Trabalhos relacionados

O documento-mestre exige que a contribuição original seja identificada por
comparação com o que já existe. Este é o levantamento inicial; ele precisa
ser aprofundado e verificado antes de qualquer afirmação de originalidade.

## O que o Maestro v0.1 usa e já é conhecido

| Técnica usada | Origem |
|---|---|
| Thompson sampling | Thompson (1933); análise moderna em Agrawal & Goyal (2012) |
| Desconto para ambientes não estacionários | Garivier & Moulines (2011, *discounted/sliding-window UCB*); Raj & Kalyani (2017, *discounted Thompson sampling*) |
| Bandits contextuais | Li et al. (2010, LinUCB); Langford & Zhang (2007, epoch-greedy) |
| Compartilhamento hierárquico de evidência | Modelos bayesianos hierárquicos / *partial pooling* (Gelman et al.) |
| Utilidade escalar com penalização de custo | Prática padrão em otimização multiobjetivo |

**Conclusão honesta:** cada peça do roteador atual é conhecida. A
combinação é razoável, mas não é, por si só, uma contribuição científica.

## Sistemas próximos

* **Mixture of Experts** (Jacobs et al., 1991; Shazeer et al., 2017; Switch
  Transformer, 2021): roteamento aprendido *dentro* de uma rede, treinado por
  gradiente. O Maestro roteia entre componentes independentes, em tempo de
  execução, sem retreino.
* **Roteadores de LLM:** FrugalGPT (Chen et al., 2023 — cascatas para reduzir
  custo), RouteLLM (Ong et al., 2024 — roteadores treinados com preferências),
  Hybrid LLM (Ding et al., 2024). Aprendem tipicamente *offline*; o Maestro
  aprende *online*. **Comparação experimental direta ainda não realizada.**
* **Frameworks de agentes / orquestração:** LangChain/LangGraph, AutoGen,
  CrewAI, Semantic Kernel. Fornecem composição e comunicação, em geral com
  roteamento definido pelo desenvolvedor ou por um LLM; pouca ênfase em
  seleção estatística auditável e reversível.
* **Seleção de algoritmos** (Rice, 1976; *algorithm portfolios*, AutoML):
  escolher o melhor solucionador por instância — problema formalmente muito
  próximo.

## Onde uma contribuição original *pode* estar (hipóteses, não fatos)

1. Integração de seleção online, avaliação contínua, memória persistente e
   **reversibilidade de política** (snapshots validados + rollback) num único
   núcleo auditável.
2. Um benchmark aberto e reprodutível que compara modelo único, regras e
   roteamento adaptativo **sob deriva, falhas e categorias inéditas** — os
   benchmarks de roteadores de LLM costumam ser estacionários.
3. Critérios de promoção de política com validação estatística antes de
   adotar qualquer mudança aprendida.

Nenhum desses pontos foi verificado contra a literatura de forma sistemática.
Próximo passo: revisão bibliográfica estruturada e comparação experimental
com RouteLLM e com uma cascata estilo FrugalGPT.
