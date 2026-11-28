# Perguntas frequentes

**O Maestro é um modelo de IA?**
Não. É um núcleo de coordenação: ele escolhe qual especialista (modelo, ferramenta ou serviço) resolve cada tarefa, mede o resultado e aprende com ele.

**Ele já funciona com GPT, Claude ou modelos locais?**
Existem adaptadores para APIs no formato OpenAI e Anthropic ([adapters.py](../src/maestro/adapters.py)), testados contra um servidor local que imita esses protocolos. A integração com provedores reais **não foi validada** neste repositório.

**Os resultados do benchmark mostram que ele é melhor que outros roteadores?**
Não. Os resultados vêm de especialistas **simulados**:

* o roteamento adaptativo vence regras fixas quando o desempenho dos especialistas muda;
* perde levemente em cenários estáveis;
* uma cascata com verificador compete de perto nos cenários de mudança.

Não há comparação com RouteLLM ou FrugalGPT originais. Veja [HIPOTESES.md](HIPOTESES.md).

**Preciso de chave de API para testar?**
Não. Testes, exemplos, benchmark e demonstração não usam nenhuma credencial.

**Posso usar o código no meu projeto?**
Ainda não há licença: o código está publicado, mas **todos os direitos estão reservados** até o proprietário escolher uma. Veja [LICENCA.md](LICENCA.md).

**O Maestro isola especialistas que travam?**
Sim, quando eles são executados com `IsolatedSpecialist`: cada um roda em processo próprio, e o timeout encerra o processo de verdade. Especialistas comuns rodam no processo do núcleo e não podem ser interrompidos. Veja `python -m maestro demo`.

**Posso usar o mesmo núcleo em várias threads?**
Sim, desde a v0.3, com testes de 2 a 100 threads. Com especialistas Python puros (CPU), mais threads não aumentam a vazão (GIL).

**Funciona no Windows?**
A CI executa a suíte em Windows, macOS e Linux. Veja o resultado em *Actions* e [INSTALACAO.md](INSTALACAO.md).
