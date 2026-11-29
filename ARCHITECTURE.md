# Arquitetura

**Idioma:** [English](docs/en/ARCHITECTURE.md) · Português (Brasil)

Visão para quem chega agora. Contratos, decisões e alternativas descartadas: [docs/ARQUITETURA.md](docs/ARQUITETURA.md);
matemática do roteamento e da detecção de mudança: [docs/MODELOS_MATEMATICOS.md](docs/MODELOS_MATEMATICOS.md).

```mermaid
flowchart LR
  T[Tarefa] --> C[Coordinator<br/>tentativas · orçamento · lock]
  C --> R[Roteador<br/>adaptativo / regras / cascata]
  C --> B[Circuit breaker<br/>por especialista]
  C --> P[Especialistas<br/>no processo ou isolados]
  P -->|JSON por pipe| W[(Processo filho<br/>spawn · timeout · reinício)]
  C --> E[Avaliador / verificador]
  E --> R
  C --> M[(Memória SQLite<br/>WAL · cadeia de hash)]
  M --> G[PolicyGate<br/>validação e rollback]
```

| Camada | Módulo | O que faz |
|---|---|---|
| Núcleo | `coordinator.py` | escolhe candidatos, pede decisão ao roteador, executa com timeout e nova tentativa, reserva orçamento atomicamente, registra decisões; seguro para várias threads |
| Roteamento | `routing.py` | Thompson sampling descontado com compartilhamento hierárquico; detector Page-Hinkley; regras fixas; cascata |
| Resiliência | `resilience.py` | circuit breaker (fechado → aberto → meio-aberto) |
| Isolamento | `isolation.py` | cada especialista em processo próprio; timeout encerra o processo (SIGTERM → SIGKILL); reinício com orçamento; limites de memória/CPU no POSIX |
| Memória | `memory.py` | episódios com cadeia de hash, snapshots de política, backup, migração |
| Política | `policy.py` | nova política só substitui a estável após teste estatístico |
| Observabilidade | `observability.py`, `redact.py` | logs JSON com mascaramento de segredos |
| Vitrine | `showcase.py`, `server.py`, `web/` | 7 cenários reais, API HTTP local protegida, interface web |
| Plataforma | `platform/` | contas, chaves cifradas (BYOK), modos de orquestração, roteamento, planos, workflows, memória, MAVE |
| Idiomas da interface | `web/i18n.js` | dicionário central inglês/português da interface da plataforma (só apresentação) |

## A vitrine

```
navegador ──HTTP (mesma origem)──► server.py (http.server, stdlib)
                                     ├─ /api/scenario → showcase.py → IsolatedSpecialist (processos reais)
                                     ├─ /api/task     → Coordinator da SESSÃO (roteador + memória próprios)
                                     └─ /api/metrics  → estado da SESSÃO
```

Segurança da vitrine: [PUBLIC_DEMO.md](PUBLIC_DEMO.md).
