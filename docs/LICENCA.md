# Escolha de licença (decisão pendente do proprietário)

**Idioma:** [English](en/LICENSING.md) · Português (Brasil)

Situação: o repositório é público e **não tem licença**. Juridicamente, isso significa "todos os direitos reservados". Qualquer pessoa pode ver o código, mas não tem permissão para usá-lo, copiá-lo, modificá-lo ou redistribuí-lo. Também não há base legal para aceitar contribuições externas.

**Bloqueio atual:** sem licença não deve haver release "pronta para uso" nem aceitação de contribuições externas
(ver [RELEASE.md](../RELEASE.md)). O restante do desenvolvimento não depende desta decisão.

## Comparação

| Licença | Uso comercial por terceiros | Obrigação ao modificar/redistribuir | SaaS concorrente com o código | Patentes | Adequação ao objetivo da TAKIMISHI |
|---|---|---|---|---|---|
| **MIT** | livre | manter o aviso de copyright | livre | silenciosa | máxima adoção; nenhuma proteção comercial |
| **Apache-2.0** | livre | aviso, NOTICE, indicar mudanças | livre | concessão explícita e retaliação | máxima adoção, com proteção de patentes; padrão corporativo |
| **GPL-3.0** | livre | redistribuições devem abrir o código | permitido **sem** abrir o código (SaaS não é distribuição) | concessão explícita | pouca proteção para um produto web |
| **AGPL-3.0** | livre | abrir o código, **inclusive quando usado via rede** | concorrente precisa publicar as modificações | concessão explícita | protege contra SaaS fechado; afasta parte das empresas; permite licença dupla |
| **Proprietária / source-available** (ex.: BSL 1.1, PolyForm Noncommercial) | proibido ou restrito | definido por você | proibido | definido por você | máxima proteção; não é "código aberto" pela definição OSI; reduz a contribuição externa |

## Modelos de negócio frequentes

1. **Apache-2.0 + produto hospedado/serviços:** a reputação é a vitrine; a receita vem da operação.
2. **AGPL-3.0 + licença comercial dupla:** quem não quer abrir o código paga. Exige que todos os contribuidores cedam direitos (CLA).
3. **Open core:** núcleo Apache-2.0 e módulos empresariais proprietários.
4. **Source-available com conversão futura** (BSL): fechado comercialmente por N anos, depois aberto.

## Pontos para decidir

* O objetivo principal é **reputação técnica e adoção** (Apache-2.0) ou **impedir exploração comercial por terceiros** (AGPL ou proprietária)?
* Cada projeto da TAKIMISHI pode ter licença própria. A escolha do Maestro não obriga as demais.
* Dependências: o núcleo não tem nenhuma; a plataforma usa `cryptography` (Apache-2.0 **ou** BSD-3-Clause), compatível
  com todas as opções; ao redistribuir pacotes que a incluam, mantenha os avisos dela. O Pyodide (MPL-2.0) da
  demonstração antiga é carregado do CDN e não é redistribuído. Detalhes: [DEPENDENCIAS.md](DEPENDENCIAS.md).
* **O MAESTRO agora é software instalado pelo usuário** (não um serviço hospedado). A cláusula de rede da AGPL só pesa
  para quem hospedar o MAESTRO modificado para terceiros; para quem instala e usa localmente, AGPL e GPL se comportam
  de forma parecida.

## Análise e recomendação (2026-11-28)

| Critério | MIT | Apache-2.0 | GPL-3.0 | AGPL-3.0 | Proprietária / BSL |
|---|---|---|---|---|---|
| Quem detém o direito autoral | autor (sempre) | autor | autor | autor | autor |
| Uso comercial por terceiros | sim | sim | sim | sim | não / com prazo |
| Redistribuição | livre, com aviso | livre, com aviso e NOTICE | código aberto obrigatório | código aberto obrigatório | proibida ou restrita |
| Obras derivadas | qualquer licença | qualquer licença | GPL | AGPL | definido por você |
| Atribuição | aviso de copyright | aviso + NOTICE + mudanças | aviso + fonte | aviso + fonte | — |
| Patentes | silêncio (risco) | concessão + retaliação | concessão | concessão | definido por você |
| Protege contra SaaS concorrente fechado | não | não | **não** | **sim** | sim |
| Vender licenças comerciais depois | difícil (já é livre) | difícil | possível (licença dupla) | **possível (licença dupla)** | sim |
| Atrai contribuição e adoção corporativa | máxima | máxima | média | baixa a média | baixa |

**Fatos relevantes para o Maestro:**

* **Uma licença permissiva é irreversível para as versões já publicadas sob ela.** Quem baixou sob MIT ou Apache mantém esses direitos para sempre.
* **AGPL e proprietária podem ser afrouxadas depois.** O caminho inverso não é possível.
* O proprietário é hoje o único autor humano das decisões, e o código foi produzido em sessões de IA a seu pedido. Isso simplifica uma licença dupla, mas **não é aconselhamento jurídico**: a titularidade de código gerado com IA deve ser confirmada com um advogado.

**Recomendação técnica:**

* Se o objetivo principal é **vitrine técnica + futura exploração comercial**, a opção mais conservadora é **AGPL-3.0 com licença comercial dupla**. Ela preserva a possibilidade de vender licenças e impede SaaS concorrente fechado.
* Outra opção é manter **todos os direitos reservados** (situação atual) até haver clareza comercial.
* Se o objetivo é **adoção máxima**, escolha **Apache-2.0**, ciente de que concorrentes poderão usar comercialmente.
* **Evite MIT**: ela não traz proteção de patentes, o que é uma desvantagem frente à Apache-2.0 sem nenhum ganho.

Para aceitar contribuições externas, em qualquer opção que não seja permissiva, adote um CLA (acordo de cessão de direitos do contribuidor).

Isto não é aconselhamento jurídico. Para a decisão final, recomenda-se um advogado de propriedade intelectual.

## Atualização (2026-11-29) — à luz do objetivo declarado

Objetivo informado pelo proprietário: **manter a propriedade intelectual e o controle estratégico**, distribuir pelo
GitHub para avaliação, e **gerar receita com empresas** (licenças, implantação, suporte). Com esse objetivo, as opções
realistas se reduzem a três:

| | A. Todos os direitos reservados + licença de avaliação | B. Source-available (PolyForm Noncommercial 1.0 ou BSL 1.1) + licença comercial | C. AGPL-3.0 + licença comercial (dupla) |
|---|---|---|---|
| Distribuição pública do código | sim (só leitura; uso precisa de permissão escrita) | sim, com termos padronizados | sim, código aberto (OSI) |
| Uso por pessoas/avaliadores | só com licença de avaliação assinada ou aceita | livre para uso **não comercial** (PolyForm) ou não produtivo (BSL, conforme a "Additional Use Grant") | livre |
| Uso comercial por empresas | só pago/autorizado | **só com licença comercial** | permitido; se modificar e oferecer via rede, precisa abrir o código |
| Modificações e redistribuição | proibidas sem autorização | permitidas nos termos (sem uso comercial) | permitidas, mantendo AGPL |
| Proteção da PI e controle | **máxima** | **alta** | média (qualquer um pode usar comercialmente sem pagar, se cumprir a AGPL) |
| Licenciamento comercial separado | sim | sim (é o modelo) | sim (para quem não quer cumprir a AGPL) |
| Adoção e confiança de desenvolvedores | baixa (atrito jurídico para testar) | média (termos claros e conhecidos; não é "open source") | alta |
| Contribuições externas | não | só com CLA | só com CLA (para manter a licença dupla) |
| Compatibilidade com dependências | `cryptography` (Apache-2.0/BSD) permite as três; manter avisos dela | idem | idem |
| Reversibilidade | pode afrouxar depois | pode afrouxar depois (BSL vira aberta na data de mudança) | publicar sob AGPL é irreversível para as versões publicadas |

**Recomendação fundamentada (a decisão é sua):** para o objetivo declarado, a opção **B — PolyForm Noncommercial 1.0.0
com licença comercial separada** é a que melhor equilibra: avaliadores e desenvolvedores testam sem pedir permissão
(o que a fase atual exige), empresas que usam comercialmente precisam de contrato (receita e controle), e a PI
permanece com o titular. A **BSL 1.1** é alternativa equivalente se você quiser liberar o uso não produtivo e
prometer abertura futura (data de mudança, ex.: 4 anos). A opção **A** maximiza controle, mas dificulta justamente a
validação independente que é a próxima etapa. A **C** favorece adoção, mas permite uso comercial gratuito.

Antes de decidir: (1) confirme com advogado a titularidade de código produzido com IA e o texto exato da licença
comercial; (2) qualquer opção exige incluir `LICENSE` na raiz, aviso no README e cabeçalho nos pacotes; (3) eu não
alterei nem escolhi a licença.
