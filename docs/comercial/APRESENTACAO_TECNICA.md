# Apresentação técnica (roteiro de ≈ 15 slides)

Use os textos como notas do apresentador. Mostre a demo ([DEMONSTRACAO.md](DEMONSTRACAO.md)) entre os slides 6 e 7.

1. **MAESTRO** — coordenação de várias IAs, no seu computador, com suas chaves. *Estado: experimental testável; sem
   validação com provedores reais ainda.*
2. **O problema** — várias IAs, abas separadas, custo invisível, dependência de um provedor, dados em mais um SaaS.
3. **A proposta** — instalar localmente, conectar chaves (BYOK), mandar a mesma tarefa para vários modelos, ver
   divergências, controlar custo.
4. **Como funciona** — diagrama de [ARQUITETURA_PRODUTO.md](ARQUITETURA_PRODUTO.md).
5. **Modos** — individual, paralelo, revisão, consolidação, sequencial, automático; equipes, planos, workflows.
6. **Roteamento explicável** — pontuação + origem de cada dado; exploração opcional; o que ele *não* sabe aparece como desconhecido.
7. **Custos honestos** — preço do seu contrato × tokens do provedor; desconhecido ≠ zero; orçamento com reserva atômica.
8. **Resiliência** — falha isolada por provedor; streaming com cancelamento; workflows que sobrevivem a reinício.
9. **Segurança** — local por padrão, cofre cifrado, CSRF, DNS rebinding, CSP, sem telemetria ([AUDITORIA_DISTRIBUICAO.md](../AUDITORIA_DISTRIBUICAO.md)).
10. **Engenharia** — ~900 testes, mutação, CI em 3 sistemas, CodeQL, gitleaks; tudo reproduzível.
11. **Benchmarks (simulados)** — tabela de [RELATORIO_BENCHMARKS.md](RELATORIO_BENCHMARKS.md), incluindo o resultado
    desfavorável do roteamento.
12. **Limitações** — sem validação real, sem licença definida, uso local de uma equipe, só texto.
13. **Como avaliar** — [ROTEIRO_AVALIACAO_EMPRESARIAL.md](ROTEIRO_AVALIACAO_EMPRESARIAL.md) em 2 semanas.
14. **Piloto** — requisitos de [REQUISITOS_PILOTO.md](REQUISITOS_PILOTO.md).
15. **Próximos passos** — validação real com 2+ provedores, licença, validação física Windows/macOS.
