# Arquitetura do produto

Detalhes de implementação e API: [docs/PLATAFORMA.md](../PLATAFORMA.md) · núcleo: [ARCHITECTURE.md](../../ARCHITECTURE.md).

```
 Navegador (127.0.0.1)                    Computador do usuário                         Internet
 ┌──────────────────┐   HTTP local   ┌──────────────────────────────────────┐   HTTPS   ┌───────────────┐
 │ Interface (HTML, │ ─────────────► │ Servidor local (stdlib http.server)  │ ────────► │ OpenAI        │
 │ JS sem framework,│  cookie de     │  ├ autenticação, sessões, CSRF, Host │  chave do │ Anthropic     │
 │ CSP estrita)     │  sessão        │  ├ orquestrador (modos, jobs, stream)│  usuário  │ Gemini        │
 └──────────────────┘                │  ├ roteador explicável               │           │ DeepSeek, xAI │
                                     │  ├ orçamento (reserva atômica)       │           └───────────────┘
                                     │  ├ planos, workflows, memória        │
                                     │  ├ adaptadores (3 protocolos)        │
                                     │  └ cofre BYOK (Fernet + master.key)  │
                                     │ SQLite (WAL): contas, chaves cifradas,│
                                     │ histórico, custos, workflows          │
                                     └──────────────────────────────────────┘
```

## Componentes

| Componente | Arquivo | Responsabilidade |
|---|---|---|
| Servidor | `platform/app.py` | rotas, cookies, CSRF, Host allowlist, limites de requisição e conexão |
| Orquestrador | `platform/orchestrator.py` | modos de execução, orçamento, custos, histórico |
| Serviços | `platform/services.py` | jobs em segundo plano, roteamento automático, planos, workflows, memória, conta |
| Roteador | `platform/router.py` | ranking por estratégia com métricas normalizadas e origem de cada dado |
| Adaptadores | `platform/providers.py` | protocolos OpenAI (também DeepSeek e xAI), Anthropic e Gemini; SSE; erros tipados |
| Cofre | `platform/vault.py` | cifra/decifra chaves por usuário; recusa chave mestra trocada |
| Banco | `platform/store.py` | SQLite com migrações e permissões 0600 |
| Simulador | `platform/simulator.py` | imita os 3 protocolos para testes e demonstração (rotulado) |

## Fronteiras de confiança

1. **Navegador ↔ servidor local:** só 127.0.0.1 por padrão; sessão em cookie HttpOnly/SameSite=Strict; POST exige
   cabeçalho próprio e Origin correto; Host fora da lista é recusado (DNS rebinding).
2. **Servidor ↔ provedores:** a chave sai do cofre só no momento da chamada, no cabeçalho exigido pelo provedor;
   mensagens de erro do provedor têm a chave removida.
3. **Respostas dos modelos:** tratadas como dado não confiável; inseridas na tela só como texto; quando reusadas em
   prompts (revisão, consolidação, memória) vão delimitadas como DADO.

## Dados e operação

Tudo em uma pasta (`~/.maestro-platform`): `platform.sqlite3` + `master.key`. Backup: `platform-admin backup`;
verificação: `platform-admin check`; diagnóstico sem segredos: `platform-admin report`. Sem telemetria: o programa
não envia nada a ninguém além das chamadas aos provedores que você conectou.
