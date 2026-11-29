# Documentação do MAESTRO — Português (Brasil)

**Idioma:** [English](../en/README.md) · Português (Brasil)

O MAESTRO tem **uma única base de código** e documentação bilíngue. A documentação em português continua nos caminhos
originais (raiz do repositório e `docs/`), para não quebrar links, o site gerado e o histórico. Este índice reúne todos
os documentos. Os marcados com **EN** também existem em inglês, com o mesmo conteúdo técnico ([índice em
inglês](../en/README.md)). Terminologia: [GLOSSARY.md](../GLOSSARY.md).

## Começar

| Documento | Conteúdo | EN |
|---|---|---|
| [README.pt-BR.md](../../README.pt-BR.md) | visão geral, capacidades e estado, arquitetura, testes, benchmarks, limitações, segurança, roadmap, licença | [README.md](../../README.md) |
| [INSTALL.md](../../INSTALL.md) · [docs/INSTALACAO.md](../INSTALACAO.md) | instalação resumida · passo a passo por sistema | [INSTALL](../en/INSTALL.md) |
| [QUICKSTART.md](../../QUICKSTART.md) | início em 2 minutos sem chaves | [QUICKSTART](../en/QUICKSTART.md) |
| [docs/PRIMEIRO_USO.md](../PRIMEIRO_USO.md) | primeiro uso da plataforma | [FIRST_USE](../en/FIRST_USE.md) |
| [docs/OPERACAO_CELULAR.md](../OPERACAO_CELULAR.md) | operar só com o celular (Codespaces + Actions) | — |
| [FAQ.md](../../FAQ.md) · [docs/FAQ.md](../FAQ.md) · [TROUBLESHOOTING.md](../../TROUBLESHOOTING.md) · [docs/SOLUCAO_DE_PROBLEMAS.md](../SOLUCAO_DE_PROBLEMAS.md) | perguntas frequentes e solução de problemas | — |

## Plataforma, MAVE e provedores

| Documento | Conteúdo | EN |
|---|---|---|
| [docs/PLATAFORMA.md](../PLATAFORMA.md) | arquitetura, dados, API HTTP, segurança e validação da plataforma | [PLATFORM](../en/PLATFORM.md) |
| [docs/MAVE.md](../MAVE.md) | validação autônoma de projetos | [MAVE](../en/MAVE.md) |
| [PROVIDERS.md](../../PROVIDERS.md) | provedores de IA e estado da validação real | [PROVIDERS](../en/PROVIDERS.md) |
| [docs/AZURE_INTEGRATION.md](../AZURE_INTEGRATION.md) | Azure OpenAI e Azure AI Foundry | — |
| [docs/VALIDACAO_REAL.md](../VALIDACAO_REAL.md) | validar com as suas chaves | — |
| [docs/EQUIPES.md](../EQUIPES.md) · [docs/WORKFLOWS.md](../WORKFLOWS.md) · [docs/MEMORIA.md](../MEMORIA.md) · [docs/CUSTOS.md](../CUSTOS.md) | modos e equipes, workflows e planos, memória, custos | — |
| [docs/ESTADO_OPERACIONAL_MAESTRO.md](../ESTADO_OPERACIONAL_MAESTRO.md) | estado operacional | — |

## Arquitetura, ciência e avaliação

| Documento | Conteúdo | EN |
|---|---|---|
| [ARCHITECTURE.md](../../ARCHITECTURE.md) · [docs/ARQUITETURA.md](../ARQUITETURA.md) | visão geral · contratos e decisões | [ARCHITECTURE](../en/ARCHITECTURE.md) (visão geral) |
| [docs/API.md](../API.md) · [CONFIGURATION.md](../../CONFIGURATION.md) · [docs/CONFIGURACAO.md](../CONFIGURACAO.md) · [docs/EXECUCAO.md](../EXECUCAO.md) | API pública, configuração, execução | — |
| [docs/MODELOS_MATEMATICOS.md](../MODELOS_MATEMATICOS.md) · [docs/BENCHMARK.md](../BENCHMARK.md) · [docs/BENCHMARK_MODOS.md](../BENCHMARK_MODOS.md) | matemática, metodologia do benchmark, benchmark dos modos | — |
| [docs/HIPOTESES.md](../HIPOTESES.md) · [docs/TRABALHOS_RELACIONADOS.md](../TRABALHOS_RELACIONADOS.md) | hipóteses, literatura | — |
| [docs/TESTES.md](../TESTES.md) | guia de testes | — |
| [EVALUATION.md](../../EVALUATION.md) · [docs/AVALIACAO_INDEPENDENTE.md](../AVALIACAO_INDEPENDENTE.md) · [docs/PROGRAMA_AVALIADORES.md](../PROGRAMA_AVALIADORES.md) · [docs/RELATORIO_AVALIACOES.md](../RELATORIO_AVALIACOES.md) | avaliação externa e independente | — |
| [docs/DOCUMENTO_MESTRE.md](../DOCUMENTO_MESTRE.md) · [docs/PROTOCOLO_TAREFAS.md](../PROTOCOLO_TAREFAS.md) | visão original, protocolo de tarefas | — |
| [DEMO_GUIDE.md](../../DEMO_GUIDE.md) · [PUBLIC_DEMO.md](../../PUBLIC_DEMO.md) · [docs/IMPLANTACAO.md](../IMPLANTACAO.md) | vitrine, segurança da vitrine, demonstração antiga | — |

## Segurança, governança e licença

| Documento | Conteúdo | EN |
|---|---|---|
| [SECURITY.md](../../SECURITY.md) | política de segurança | bilíngue |
| [docs/AUDITORIA.md](../AUDITORIA.md) · [docs/AUDITORIA_SEGURANCA.md](../AUDITORIA_SEGURANCA.md) · [docs/AUDITORIA_ENGENHARIA.md](../AUDITORIA_ENGENHARIA.md) · [docs/AUDITORIA_DISTRIBUICAO.md](../AUDITORIA_DISTRIBUICAO.md) | auditorias | — |
| [docs/PRIVACIDADE.md](../PRIVACIDADE.md) · [docs/DEPENDENCIAS.md](../DEPENDENCIAS.md) | privacidade, dependências e licenças | — |
| [docs/LICENCA.md](../LICENCA.md) | opções de licença (decisão pendente) | [LICENSING](../en/LICENSING.md) |
| [CONTRIBUTING.md](../../CONTRIBUTING.md) · [CODE_OF_CONDUCT.md](../../CODE_OF_CONDUCT.md) | contribuição e conduta | bilíngues |
| [ROADMAP.md](../../ROADMAP.md) · [RELEASE.md](../../RELEASE.md) · [CHANGELOG.md](../../CHANGELOG.md) | roadmap, release, histórico | [ROADMAP](../en/ROADMAP.md) |
| [docs/comercial/](../comercial/README.md) | material para empresas | — |

## Interface

A interface da plataforma é bilíngue (inglês / português do Brasil). Na primeira visita segue o idioma do navegador;
o seletor **Idioma / Language** no topo troca a qualquer momento e a escolha fica salva no navegador. A camada de
tradução (`src/maestro/web/i18n.js`) só muda o que é exibido: identificadores, valores da API, estados guardados e
dados não são traduzidos.
