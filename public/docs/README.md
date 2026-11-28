# Maestro — Núcleo de Coordenação Adaptativa

> Prova de conceito da *Arquitetura Universal de Inteligência Adaptativa*.
> Princípio orientador: **construir, executar, medir, validar, corrigir e evoluir.**

Maestro é um núcleo que coordena especialistas: modelos, ferramentas e serviços. Para cada tarefa ele:

1. descobre quem é capaz e está disponível;
2. escolhe um especialista com base no desempenho observado, na incerteza estatística, no custo e na latência;
3. executa com timeout, circuit breaker e orçamento;
4. avalia o resultado e aprende com ele;
5. registra cada decisão numa memória com verificação de integridade.

Uma política nova só substitui a estável depois de passar por validação estatística.

**Versão 0.2.0.** Demonstração interativa: veja [Implantação](docs/IMPLANTACAO.md). O site executa este código Python no navegador.

![Página inicial](docs/figures/home.png)

---

## Estado real (classificação por funcionalidade)

Legenda das classificações:

| Classificação | Significado |
|---|---|
| IMPLEMENTADA | O código existe |
| TESTADA | Há testes automatizados |
| VALIDADA EXPERIMENTALMENTE | Há benchmark reproduzível com teste estatístico |
| PARCIAL | Só parte da funcionalidade existe |
| EXPERIMENTAL | Funciona, mas o escopo é mínimo |
| PLANEJADA | Ainda não existe |
| BLOQUEADA | Depende de algo indisponível |

| Funcionalidade | Classificação |
|---|---|
| Núcleo: candidatos, roteamento, execução isolada, avaliação, nova tentativa | TESTADA |
| Timeout, circuit breaker, orçamento com custo observado, requisitos por tarefa | TESTADA |
| Verificador de produção separado do gabarito | TESTADA |
| Roteador adaptativo (Thompson sampling descontado + compartilhamento hierárquico) | VALIDADA EXPERIMENTALMENTE |
| Detecção de mudança de regime (Page-Hinkley) | VALIDADA EXPERIMENTALMENTE |
| Reaquecimento do roteador a partir da memória (H9) | VALIDADA EXPERIMENTALMENTE |
| Memória SQLite v2: migração, cadeia de hash, namespaces, backup, expiração, concorrência | TESTADA |
| Portão de validação de políticas e rollback | TESTADA |
| Base de conhecimento epistêmica e diagnóstico intervencional de alarmes | EXPERIMENTAL |
| Ferramentas exatas (`ToolSpecialist`) | TESTADA |
| Adaptadores OpenAI-compatível e Anthropic | TESTADA (contra servidor local) |
| Uso de modelos reais | BLOQUEADA (sem credenciais neste ambiente) |
| Comparação com cascata estilo FrugalGPT | PARCIAL (inspirada, não a original) |
| Comparação com RouteLLM | PLANEJADA |
| Decomposição de objetivos em subtarefas | PLANEJADA |
| Grafos causais estruturais e inferência probabilística | PLANEJADA |
| Isolamento por processo/sandbox | PLANEJADA |
| Site com laboratório executando o código real | TESTADA (Chromium, celular, CSP de produção) |

**Os especialistas do benchmark e da demonstração são simulados**: solucionadores exatos que injetam erros de propósito. Os números abaixo medem algoritmos de roteamento sob condições controladas. Eles não medem modelos de IA reais.

---

## Resultados (10 sementes, IC 95%, teste de permutação + Holm)

Utilidade por tarefa: `U = acerto − 0,05·custo − 0,1·latência`. Tabelas completas em [`benchmarks/results/RESULTS.md`](benchmarks/results/RESULTS.md).

| Cenário | A. modelo único | B. regras | C. adaptativo | C+ adaptativo com detecção | Cascata | Oráculo |
|---|---|---|---|---|---|---|
| estacionário | 0,569 | **0,894** | 0,891 | 0,891 | 0,867 | 0,894 |
| deriva abrupta | 0,559 | 0,718 | 0,766 | 0,782 | **0,788** | 0,803 |
| deriva gradual | 0,567 | 0,765 | 0,790 | **0,805** | **0,805** | 0,817 |
| queda e recuperação | 0,564 | 0,803 | 0,802 | 0,820 | **0,824** | 0,849 |
| mudança de preço | 0,566 | **0,800** | 0,799 | 0,799 | **0,800** | 0,804 |
| mudança de latência | 0,570 | 0,840 | **0,844** | **0,844** | 0,817 | 0,852 |
| indisponibilidade | 0,566 | **0,869** | 0,866 | 0,864 | 0,845 | 0,869 |
| categoria inédita | 0,573 | **0,893** | 0,889 | 0,889 | 0,864 | 0,893 |
| falhas técnicas 10% | 0,538 | **0,853** | 0,840 | 0,841 | 0,816 | 0,853 |
| orçamento limitado | 0,139 | **0,698** | 0,676 | 0,676 | 0,444 | 0,698 |
| feedback ruidoso | 0,565 | 0,722 | 0,761 | 0,776 | **0,789** | 0,810 |

### C+ (adaptativo com detecção) contra B (regras), diferença pareada na utilidade geral

| Resultado | Cenários (diferença; p ajustado por Holm) |
|---|---|
| **Vence** | deriva abrupta (+0,064; 0,02), deriva gradual (+0,041; 0,02), feedback ruidoso (+0,054; 0,02), recuperação (+0,016; 0,02) |
| **Perde, pouco mas de forma significativa** | estacionário (−0,004), inédita (−0,005), indisponibilidade (−0,006), falhas (−0,012), orçamento (−0,022) |
| **Sem diferença** | preço, latência |

### Leitura honesta

* As regras partem do **melhor mapeamento verdadeiro inicial**. Num mundo que não muda, elas são ótimas por construção, e o adaptativo paga pela exploração.
* A vantagem do adaptativo é real e específica: **reagir quando o desempenho dos especialistas muda**. A detecção de mudança reforça essa vantagem de forma significativa (+0,015 a +0,018 em deriva, recuperação e feedback ruidoso).
* **A cascata estilo FrugalGPT empata ou supera o C+ em deriva, recuperação e feedback ruidoso.** Ela paga por um verificador (90% de acerto, custo 0,1) e escala quando ele rejeita a resposta. Em compensação, perde nos cenários estacionário, de latência, de indisponibilidade, de categoria inédita, de falhas e de orçamento (−0,23 no orçamento).
* **H9 sustentada.** Um roteador reaquecido a partir da memória episódica rende +0,041 ± 0,015 de utilidade nas primeiras 100 tarefas (p = 0,002). Aqui a memória muda o comportamento de forma mensurável.
* **Diagnóstico intervencional.** Dos 24 alarmes de queda no cenário de deriva, 20 foram confirmados por sondagem controlada, 0 refutados e 4 ficaram indecisos. O cenário estacionário teve 0 alarmes.

Conclusão: **não há vantagem geral demonstrada.** Há vantagem demonstrada, em ambiente simulado, sob mudança de desempenho. E há uma alternativa conhecida, a cascata com verificador, que compete de perto nesse mesmo regime.

---

## Instalação e uso

```bash
pip install -e ".[dev]"
pytest                                                           # 98 testes (+2 de navegador opcionais)
python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results
python scripts/build_site.py && python scripts/serve_site.py      # site local
```

Exemplos de API, incluindo modelos de linguagem: [docs/API.md](docs/API.md).

## Documentação

* [Documento-mestre](docs/DOCUMENTO_MESTRE.md)
* [Auditoria técnica](docs/AUDITORIA.md)
* [Arquitetura](docs/ARQUITETURA.md)
* [API e instalação](docs/API.md)
* [Modelos matemáticos](docs/MODELOS_MATEMATICOS.md)
* [Metodologia do benchmark](docs/BENCHMARK.md)
* [Hipóteses](docs/HIPOTESES.md)
* [Trabalhos relacionados](docs/TRABALHOS_RELACIONADOS.md)
* [Implantação](docs/IMPLANTACAO.md)
* [Segurança](SECURITY.md) · [Auditoria de credenciais](docs/AUDITORIA_SEGURANCA.md)
* [Roadmap](ROADMAP.md)
* [Changelog](CHANGELOG.md)
* [Contribuindo](CONTRIBUTING.md)

## Sobre

O Maestro é uma das primeiras demonstrações públicas da TAKIMISHI, que mantém outros projetos de pesquisa e desenvolvimento em andamento, não descritos aqui.

## Licença

**Decisão pendente.** As opções estão em [docs/LICENCA.md](docs/LICENCA.md). Até a decisão, todos os direitos estão reservados ao autor.
