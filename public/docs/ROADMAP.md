# Roadmap

Cada item só é concluído com especificação, implementação, testes e critério de aceitação objetivo.

## Concluído
- [x] v0.1: formalização, núcleo, três estratégias, memória, benchmark com 4 cenários
- [x] v0.2: auditoria e correções; resiliência; adaptadores; memória v2; portão de políticas; conhecimento epistêmico; benchmark com 11 cenários; site

## Próximo (v0.3)
- [ ] **Validar adaptadores com modelos reais** (exige credenciais ou modelo local) e montar um conjunto de tarefas público (subconjuntos de GSM8K/HumanEval) com avaliadores
- [ ] Comparação com RouteLLM nas mesmas tarefas reais
- [ ] Isolamento de especialistas em subprocesso, com limites de CPU e memória
- [ ] Decomposição de tarefas compostas em subtarefas
- [ ] Reduzir a taxa de alarmes falsos do Page-Hinkley para especialistas ruidosos (ajuste em sementes de validação 100+)
- [ ] Integrar um verificador ao roteador adaptativo, combinando os pontos fortes da cascata

## Médio prazo
- [ ] Grafo causal estrutural com testes contrafactuais em dados sintéticos de causalidade conhecida
- [ ] Execução assíncrona/paralela e agregação de múltiplos especialistas
- [ ] Monitoramento do site (uptime e erros de JavaScript)
- [ ] Reutilização da arquitetura em uma segunda aplicação distinta, como evidência de universalidade

## Decisões pendentes do responsável
- [ ] Licença ([docs/LICENCA.md](docs/LICENCA.md))
- [ ] Domínio próprio
