# Hipóteses

Estados possíveis:

* **sustentada**: há evidência experimental, no escopo indicado;
* **não sustentada**: o experimento não apoiou a hipótese;
* **em aberto**: ainda não há experimento.

Toda a evidência vem do benchmark v2: 10 sementes, teste de permutação pareado e correção de Holm. Os especialistas são simulados.

| # | Hipótese | Estado | Evidência |
|---|---|---|---|
| H1 | O roteamento adaptativo supera as regras estáticas quando o desempenho dos especialistas muda | **Sustentada** | C+ − B: deriva +0,064, gradual +0,041, recuperação +0,016, feedback ruidoso +0,054 (todos p_Holm ≈ 0,02) |
| H2 | O roteamento adaptativo supera regras bem configuradas num ambiente estável | **Não sustentada** | estacionário −0,004; inédita −0,005 |
| H3 | O custo de exploração é pequeno num ambiente estável | **Sustentada** | perda < 0,5 p.p. de utilidade |
| H4 | O compartilhamento hierárquico permite lidar com categorias inéditas | **Sustentada só para categorias de domínio conhecido**; não diferencia das regras por prefixo | cenário `novel` |
| H5 | Vários especialistas são mais eficientes que um modelo único | **Sustentada no ambiente simulado**; o resultado decorre dos perfis escolhidos | todas as estratégias superam A |
| H6 | O desconto γ é necessário para se adaptar à deriva | **Sustentada** | γ = 1,0 tem a pior utilidade em `drift` (0,745) |
| H7 | O adaptativo recupera falhas técnicas melhor que as regras | **Não sustentada** | `faults` −0,012; `outage` −0,006 |
| H8 | Os resultados se mantêm com modelos reais | Em aberto (**bloqueada**) | sem credenciais |
| H9 | Reaquecer o roteador a partir da memória melhora o início de uma sessão | **Sustentada** | +0,041 ± 0,015, p = 0,002 |
| H10 | A detecção explícita de mudança melhora o adaptativo sem custo em ambiente estável | **Sustentada** | C+ − C: +0,015 a +0,018 nos cenários de mudança; 0,000 no estacionário (0 alarmes) |
| H11 | O adaptativo supera uma cascata com verificador | **Não sustentada em geral** | a cascata é melhor ou igual em deriva, recuperação e feedback ruidoso; pior em estacionário, latência, falhas, inédita, indisponibilidade e orçamento |
| H12 | A sondagem intervencional distingue degradação real | **Sustentada (escopo mínimo)** | `drift`: 20 de 24 alarmes confirmados, 0 refutados |
| H13 | Mecanismos causais estruturais melhoram as decisões | Em aberto | não implementados |
