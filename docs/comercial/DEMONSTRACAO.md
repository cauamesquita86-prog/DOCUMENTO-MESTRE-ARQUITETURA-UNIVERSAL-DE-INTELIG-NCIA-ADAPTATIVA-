# Demonstração reproduzível (15 min, sem expor chaves)

**Versão automática (sem credenciais, 10 atos):** `python scripts/demo_empresarial.py --pausa` — problema, proposta,
integração, paralelo, comparação, consolidação, roteamento, custos (com recusa de orçamento), segurança local e
workflow que sobrevive a reinício. Tudo contra o SIMULADOR, rotulado. Resultados reais, quando existirem, ficam em
`benchmarks/results/REAL_*.md` e são mostrados à parte.

## Preparação (antes da reunião)

1. `sh scripts/start/maestro.sh --simulator --data ~/maestro-demo` (Windows: `scripts\start\maestro.bat --simulator --data %USERPROFILE%\maestro-demo`).
   Pasta separada: a demo não mistura dados com o seu uso real.
2. Crie a conta `demo@example.invalid`; conecte **OpenAI, Anthropic e Gemini** marcando "usar simulador" (chaves
   `sim-key-demo-0001`, …). A faixa "Simulador local ativo" fica visível o tempo todo — **diga isso em voz alta**.
3. Em Modelos, cadastre preços fictícios **e diga que são fictícios** (ex.: 1 / 4 US$ por 1M).
4. Opcional, com IA real: use uma pasta de dados separada, uma chave com limite baixo no console do provedor, defina
   *Por execução* = US$ 0,05 e *Diário* = US$ 1 em Consumo, e conecte a chave **antes** da reunião (nunca digite chave com a tela compartilhada).

## Roteiro

| min | Ação | Mensagem |
|---|---|---|
| 0–2 | Painel e Conexões | local, BYOK, chave cifrada, só 4 últimos caracteres |
| 2–5 | Paralelo com 3 modelos: "Quanto é 17 * 23 + 4?" | respostas lado a lado; a comparação (sem IA) aponta o número divergente (396 vs 395) |
| 5–7 | Consolidação | a síntese preserva DIVERGÊNCIAS em vez de esconder |
| 7–9 | Automático (equilibrada, n=2), depois "menor custo" | o ranking muda e mostra de onde veio cada dado |
| 9–11 | Cancelar: conecte `sim-drip-demo-0001` e execute; clique Cancelar | interrompe na hora; custo parcial = desconhecido, não zero |
| 11–13 | Workflows → Carregar exemplo → Executar → Aprovar | pausa para humano; sobrevive a reinício (Ctrl+C e iniciar de novo) |
| 13–15 | Consumo e Histórico; limitações | sem validação real ainda; benchmarks simulados (mostre o resultado desfavorável do roteamento) |

## Versão sem interface (terminal, para gravação)

`python scripts/multimodel_scenarios.py` executa os 5 provedores e os cenários A–G e imprime a tabela de evidências.
