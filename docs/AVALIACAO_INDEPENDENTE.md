# Avaliação independente da plataforma MAESTRO

Para desenvolvedores e empresas que queiram avaliar a **plataforma multimodelo** sem ajuda do autor. Para o núcleo
de coordenação (cenários e vitrine), use [EVALUATION.md](../EVALUATION.md).

**O que NÃO coletamos nem pedimos:** chaves de API, tokens, senhas, e-mails, nomes de clientes, conteúdo das tarefas ou
das respostas. O relatório automático (`platform-admin report`) contém só contagens e estados — revise-o antes de enviar.

## Roteiro (30–60 min)

| # | Etapa | Como | Registre |
|---|---|---|---|
| 1 | Ambiente | SO e versão, `python --version`, `git rev-parse --short HEAD` | — |
| 2 | Instalar e iniciar | [PRIMEIRO_USO.md](PRIMEIRO_USO.md) §3 | funcionou na 1ª tentativa? mensagens confusas? |
| 3 | Diagnóstico | `python -m maestro doctor` | "Ambiente pronto."? |
| 4 | Simulador | iniciar com `--simulator`, conectar 2+ provedores marcando "usar simulador" | a tela deixa claro que é simulado? |
| 5 | Execuções | Individual, Paralelo, Consolidação, Automático | ficou claro o que fazer e quando terminou/falhou? |
| 6 | Falhas | Conectar com chave `sim-bad-teste-0000` (simulador); cancelar uma execução longa (`sim-drip-...`) | mensagem útil? |
| 7 | Workflows | Workflows → Carregar exemplo → Salvar → Executar → Aprovar | a pausa e a retomada fazem sentido? |
| 8 | Reinício | Ctrl+C, iniciar de novo, entrar | conta, conexões e histórico continuam? |
| 9 | Provedores reais (opcional, custa dinheiro) | [VALIDACAO_REAL.md](VALIDACAO_REAL.md) §8: `platform-admin validate-real --max-usd 0.05`, com **limite de orçamento** antes | quais provedores, se funcionou, latência e custo observados |
| 10 | Reprodutíveis | `python scripts/smoke_platform.py` · `python scripts/multimodel_scenarios.py` · `python scripts/modes_benchmark.py` · `python scripts/demo_empresarial.py` | saída final de cada um |
| 11 | Testes | `pip install -e ".[dev,platform]" && pytest -q` | contagem passed/failed/skipped |
| 12 | Relatório sem segredos | `python -m maestro platform-admin report --out maestro-diagnostico.json` | anexe se quiser (revise antes) |

## Como enviar

Abra uma issue com o modelo **"Avaliação da plataforma"** (Issues → New issue). Vulnerabilidades: **não** abra issue
pública; use *Security → Report a vulnerability* ([SECURITY.md](../SECURITY.md)).

## Ficha (copie se preferir enviar por outro canal)

```
Sistema operacional / versão:
Python:
Commit:
Como instalou (script de partida / pip manual / outro):
Provedores testados (simulado | real): OpenAI [ ] Anthropic [ ] Gemini [ ] DeepSeek [ ] xAI [ ]
Funcionalidades usadas: individual [ ] paralelo [ ] consolidação [ ] revisão [ ] sequencial [ ] automático [ ]
                        workflows [ ] planos [ ] memória [ ] orçamento [ ] 2FA [ ] backup/restauração [ ]
Problemas encontrados (passos, o que esperava, o que aconteceu, código de requisição mostrado na tela):
Resultados (ex.: saída de smoke_platform.py, contagem do pytest, latência/custo reais observados):
Ficou claro o que é real e o que é simulado? (sim / parcialmente / não)
Sugestões:
```
