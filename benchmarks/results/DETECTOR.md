# Avaliação do detector de mudança

Gerado por `python scripts/evaluate_detector.py` (200 sequências de 1200 observações por cenário; sementes de validação 1000–1199; δ=0,05, λ=4, min_samples=10, warmup=20).

*Antes* = Page-Hinkley com limiar fixo (v0.2.0). *Agora* = δ e λ escalados pela variância da linha de base do especialista (padrão atual).

| cenário | antes: alarmes falsos/1000 | antes: recall / atraso mediano (p90) | agora: alarmes falsos/1000 | agora: recall / atraso mediano (p90) |
|---|---|---|---|---|
| estável p=0,97 | 0.01 | — | 0.01 | — |
| estável p=0,95 | 0.17 | — | 0.10 | — |
| estável p=0,80 | 4.92 | — | 0.04 | — |
| estável p=0,60 | 10.88 | — | 0.02 | — |
| picos isolados (3 falhas) | 0.97 | — | 0.29 | — |
| dados ausentes (20% NaN) | 0.10 | — | 0.05 | — |
| queda abrupta 0,95→0,30 | 0.14 | 1.000 / 6.0 (9) | 0.05 | 1.000 / 6.0 (10) |
| queda pequena 0,95→0,75 | 0.14 | 1.000 / 23.0 (46) | 0.05 | 1.000 / 26.0 (51) |
| queda ruidosa 0,80→0,40 | 4.85 | 1.000 / 8.0 (18) | 0.02 | 0.995 / 21 (34) |
| degradação gradual 0,95→0,30 | 0.14 | 1.000 / 72.0 (100) | 0.05 | 1.000 / 76.0 (108) |
| melhora 0,40→0,90 | 10.67 | 0.975 / 7 (14) | 0.00 | 1.000 / 21.0 (28) |
