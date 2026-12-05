# Relatório de segurança (2026-12-05)

Complementa `docs/AUDITORIA_SEGURANCA.md` (matriz anterior). Ferramentas executadas localmente.

## Ferramentas

| ferramenta | resultado | análise |
|---|---|---|
| bandit 1.x (`bandit -r src`) | 0 alta; 10 média; 34 baixa | Médias = 8× B608 (SQL com nomes de tabela FIXOS no código, valores sempre parametrizados) e 2× B104 (comparação com a string "0.0.0.0", não bind) → **falsos positivos** (verificados linha a linha). Baixas: subprocess sem shell, `random` não criptográfico em simulação, `try/except/pass` — sem achado explorável. |
| pip-audit | sem dependências de execução (`dependencies = []`) | Só o ambiente de desenvolvimento foi listado; pacotes do sistema não auditáveis (pillow/python-apt do SO) |
| gitleaks (diretório) | 2 achados | Ambos em `tests/__pycache__/*.pyc` (ignorados pelo git) — o token de TESTE fictício de `test_mave.py`; nenhum segredo real nem versionado |
| gitleaks (histórico Git, 144 commits) | 0 achados | nenhum segredo em nenhum commit do histórico |
| mutation testing (segurança) | 67/67 mutantes mortos | inclui CSRF, Origin, limites, cotas, MAVE, rede do Discovery |

## Vulnerabilidades CONFIRMADAS e corrigidas nesta auditoria

| ID | gravidade | achado | correção | teste |
|---|---|---|---|---|
| SEC-1 | P1 (integridade financeira) | `usage` do provedor sem validação: `prompt_tokens` negativo gerava custo NEGATIVO (reproduzido: −US$ 999.999,995), reduzindo o gasto registrado → orçamento do usuário e teto global contornáveis por endpoint compatível configurado pelo próprio usuário | `usage_tokens()` valida (inteiro finito 0..10^8); inválido → custo desconhecido cobrado pela estimativa | `tests/test_usage_integrity.py` (8 formas inválidas) |
| SEC-2 | P1 | `usage` NaN fazia a finalização do run falhar (`IntegrityError: NOT NULL runs.cost_est`) | idem | idem |
| SEC-3 | P2 | provedor sem `usage` → custo registrado 0 (orçamento subestimado) | registra estimativa conservadora, `cost_known=0` | `test_missing_usage_is_charged_at_the_estimate_not_zero` |

## Superfície nova (Discovery em rede) — defesas testadas

Desligado por padrão; HTTPS; lista exata de hosts; recusa de 10 formas de endereço interno (loopback, RFC1918,
169.254.169.254, ::1, fc00::, 0.0.0.0, CGNAT, IPv4 mapeado em IPv6, mistura público+privado); conexão fixada no IP
validado (anti-rebinding); 3xx nunca seguido; limite de tamanho com e sem Content-Length; Content-Type; orçamento de
requisições; origem "network" não pode ser declarada por fonte arbitrária. `tests/test_discovery_net.py` (29 testes).

## Limitações (não resolvidas)

* Revisão manual de XSS/CSP da UI web não foi refeita nesta rodada (coberta pela auditoria anterior + testes e2e).
* Sem teste de penetração externo.
