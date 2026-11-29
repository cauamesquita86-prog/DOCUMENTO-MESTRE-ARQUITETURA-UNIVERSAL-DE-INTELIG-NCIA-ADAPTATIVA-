# Benchmark dos analisadores do MAVE

Projetos sintéticos gerados com semente fixa. Mediana de 3 repetições. Python 3.13.18, 4 CPUs, x86_64, 2026-11-29. Tempos dependem da máquina: compare na mesma.

| analisador | arquivos | relógio (s) | CPU (s) | pico de memória (MiB) | saída |
|---|---:|---:|---:|---:|---|
| Python (ArchModel + summary) | 50 | 0.0119 | 0.0119 | 0.35 | módulos=56 arestas=196 ciclos=0 |
| TypeScript (PolyglotModel + summary) | 50 | 0.006 | 0.006 | 0.13 | arquivos=50 arestas=240 dinâmicas=47 |
| ecossistemas (mave_eco) | 50 | 0.0004 | 0.0004 | 0.01 | achados=0 |
| Python (ArchModel + summary) | 500 | 0.1167 | 0.1158 | 2.27 | módulos=551 arestas=2015 ciclos=0 |
| TypeScript (PolyglotModel + summary) | 500 | 0.0963 | 0.0963 | 1.41 | arquivos=500 arestas=2489 dinâmicas=492 |
| ecossistemas (mave_eco) | 500 | 0.0003 | 0.0003 | 0.01 | achados=0 |
| Python (ArchModel + summary) | 3000 | 0.8887 | 0.8792 | 15.66 | módulos=3301 arestas=12101 ciclos=0 |
| TypeScript (PolyglotModel + summary) | 3000 | 0.3816 | 0.3807 | 8.6 | arquivos=3000 arestas=14988 dinâmicas=2994 |
| ecossistemas (mave_eco) | 3000 | 0.0003 | 0.0003 | 0.01 | achados=0 |
| painel (mave_overview, 200 execuções) | 200 | 0.0023 | 0.0023 | 0.45 | propostas=200 |
| painel concorrente (8 threads × 20 leituras) | 200 | 0.5034 | — | — | erros=0 latência mediana=0.0223s p95=0.0457s |
