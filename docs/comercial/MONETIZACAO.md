# Oportunidades comerciais — análise e requisitos

**Premissas:** distribuição como software local pelo GitHub; sem SaaS hospedado pelo proprietário; licença **ainda não
escolhida** (nada aqui a escolhe). Não há evidência de demanda nem de disposição a pagar — cada linha lista o que
precisaria ser verdade e como testar barato antes de investir.

## Dependência da licença

| Fonte de receita | MIT / Apache-2.0 | AGPL-3.0 | Source-available (BSL, PolyForm) | Proprietária |
|---|---|---|---|---|
| Licença comercial do software | inviável (uso já é livre) | viável como **licença dupla** (exige CLA de contribuidores) | viável (uso comercial pago) | viável |
| Implantação e configuração | viável | viável | viável | viável |
| Personalização / versões especializadas | viável (terceiros também podem) | viável; derivados distribuídos precisam abrir código | viável, controlado | viável, controlado |
| Integrações empresariais (SSO, cofres, proxies) | viável como serviço ou módulo fechado (open core) | módulo fechado só com licença dupla | viável | viável |
| Suporte técnico por contrato | viável | viável | viável | viável |
| Auditoria e consultoria de integração multimodelo | viável | viável | viável | viável |

Exclusividade e direitos de revenda só podem ser oferecidos onde a licença escolhida reserva esses direitos ao
proprietário (não em MIT/Apache-2.0 para o código já publicado).

## Oportunidades, requisitos e teste de baixo custo

| Oportunidade | O que precisa ser verdade | Requisitos antes de vender | Teste barato |
|---|---|---|---|
| Implantação assistida | empresas querem multimodelo local mas não têm tempo de configurar | validação real; guia de implantação; contrato de serviço | oferecer 2–3 implantações-piloto e medir horas e interesse em pagar |
| Suporte por contrato | uso contínuo em equipes | canal de suporte, SLA realista, versões estáveis numeradas | perguntar nas avaliações independentes se pagariam e quanto |
| Integrações (SSO, cofre corporativo, proxy, log central) | piloto pede isso | arquitetura de módulos; testes; licença que permita módulo fechado ou serviço | coletar pedidos reais nas avaliações antes de construir |
| Versões especializadas (ex.: revisão jurídica, código) | um nicho valoriza fluxos prontos | conhecimento do domínio; avaliação real no nicho; cuidado com promessa de resultado | workflow de exemplo + 3 entrevistas no nicho |
| Consultoria de avaliação multimodelo | empresas querem saber qual IA usar com dados próprios | protocolo real ([BENCHMARK_MODOS.md](../BENCHMARK_MODOS.md)) executado ao menos uma vez | publicar um estudo real próprio e ver quem procura |
| Licença comercial / dupla | terceiros querem embutir ou redistribuir | licença escolhida; CLA; contrato-modelo revisado por advogado | depois da escolha da licença |

## Riscos

* Provedores mudam APIs, preços e termos; adaptadores exigem manutenção contínua.
* Produtos de grandes empresas e projetos abertos concorrentes no mesmo espaço.
* Responsabilidade por conselhos de IA em domínios regulados — evitar promessas de resultado.
* Receita de serviços não escala sem pessoas.

## Ordem sugerida (decisão do proprietário)

1. Escolher a licença. 2. Validar com provedores reais. 3. Coletar ≥ 5 avaliações independentes. 4. Só então
precificar serviços com base no que foi pedido.
