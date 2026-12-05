# Segurança final (2026-12-05)

Ferramentas: bandit (`-ll`), gitleaks 8 (árvore e histórico), revisão manual do diff, testes adversariais.

| verificação | resultado |
|---|---|
| bandit | 10 achados médios (8 B608 SQL montado, 2 B104 bind 0.0.0.0) — **mesmos 10 da auditoria anterior, todos falsos positivos já analisados**; **nenhum** nos arquivos novos/alterados (`workqueue.py`, `memory.py`, `observability.py`, `feedback.py`, `orchestrator.py`) |
| gitleaks histórico | **0 achados** |
| gitleaks árvore | 2 achados, só em `tests/__pycache__/*.pyc` ignorados pelo Git (token de TESTE de `test_mave.py`) |
| segredos impressos/gravados | nenhum; a sondagem real usou chave sabidamente inválida; a chave ecoada pela OpenAI saiu redigida (`***`) |
| SQL nos módulos novos | só parâmetros `?`; nenhuma interpolação de dado externo |
| métricas | não carregam conteúdo nem ids de tarefa (teste); rótulos escapados (teste); cardinalidade limitada (teste) |
| `/metrics` | agregado do processo; sem dados de sessão; passa pelo mesmo controle de host e limite de taxa do servidor |
| fila | não executa payload (JSON puro, `json.loads`); sem `pickle`/`eval`; arquivo local |
| Discovery rede | inalterado: desligada por padrão; allowlist, SSRF (IPs privados, ::ffff:), redirecionamento, tamanho, tipo, conexão fixada no IP resolvido (contra troca de IP/rebinding) — 29 casos passam |
| finanças | repetição insegura removida (timeout/502/504); custo talvez cobrado nunca zero; `cost_state` explícito |
| DoS de memória | sessão HTTP limitada (era ilimitada em RAM) |

Mutação de controles de segurança: 77/77 núcleo (inclui cerca da fila, backpressure, idempotência, retenção,
repetição após timeout, custo talvez-cobrado) e 21/21 ponte.

Não refeito nesta fase (sem mudança de código nessas áreas): auditoria manual de CSRF/XSS/CORS/cabeçalhos/autorização
da plataforma — cobertos pelos testes existentes, que continuam passando (`test_server.py`, `test_platform*`,
`test_v08_security.py`).
