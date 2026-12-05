# Prontidão para produção — MAESTRO / DOCUMENTO-MESTRE

Data: 2026-12-05. **Conclusão: NÃO está pronto para produção empresarial.** Está pronto para uso em **uma máquina**,
por equipe pequena, atrás de HTTPS, com os riscos residuais abaixo aceitos pelo operador. Este documento não é uma
certificação; cada item diz o que existe e qual evidência o sustenta.

Legenda: **IV** implementado e validado (testes + CI) · **IP** implementado parcialmente · **VL** validado apenas
localmente · **SIM** simulado · **PI** pendente de infraestrutura · **PE** pendente de validação externa ·
**NI** não implementado.

## 1. Arquitetura atual

Processo Python único (só biblioteca padrão em execução; `cryptography` opcional para o cofre), servidor HTTP
próprio (`ThreadingHTTPServer`), SQLite em modo WAL (`platform.sqlite3`), cofre de chaves por usuário, adaptadores
HTTP para 7 famílias de provedores, roteador adaptativo, MACS (controle de autonomia com kill switch e aprovações),
MAVE (validação de código), motor Discovery (fontes locais/fixture, banco SQLite próprio). Detalhes:
[ARQUITETURA.md](ARQUITETURA.md), [PLATAFORMA.md](PLATAFORMA.md).

## 2. Itens

| Área | Item | Estado | Evidência / observação |
|---|---|---|---|
| Dependências | nenhuma dependência de execução; dev: pytest, ruff, cryptography | IV | `pyproject.toml`; CI |
| Infraestrutura | uma máquina, disco local persistente, proxy HTTPS na frente | IP | [IMPLANTACAO.md](IMPLANTACAO.md); não há manifesto de orquestração |
| Segurança | sessões, CSRF, CSP, isolamento entre usuários, limitador, cofre | VL + CI | [AUDITORIA_SEGURANCA.md](AUDITORIA_SEGURANCA.md) (matriz 2026-12-05) |
| Segurança | pentest / DAST / revisão por terceiros | PE | não realizado |
| Persistência | migrações versionadas (v11), transações `BEGIN IMMEDIATE`, rollback de COMMIT falho | IV | `test_v8_to_v9…`, `test_v10_to_v11…`, `test_failed_commit…` |
| Integridade financeira | tetos por usuário e global; reservas no banco; chamadas "em andamento" reconciliadas; somas em nano-dólar inteiro | VL + CI | N-10…N-25 em [CONSOLIDACAO_PENDENCIAS.md](CONSOLIDACAO_PENDENCIAS.md) |
| Integridade financeira | teto global entre **servidores** | PI | exige banco compartilhado (PostgreSQL) — ver §3 |
| Escalabilidade | vários processos na MESMA máquina (SQLite + reservas no banco) | VL | `test_global_cap_holds_across_real_processes` |
| Escalabilidade | horizontal (vários servidores) | NI | SQLite local; sem fila/coordenação distribuída |
| Backup | `maestro admin backup` (API de backup do SQLite, consistente com o banco em uso) | VL | `test_admin_cli_backup_restore_reset_check` |
| Restore | `maestro admin restore` (preserva o banco atual; exige parar a plataforma) | VL | `test_admin_cli_backup_restore_reset_check` (verifica integridade do backup antes de restaurar) |
| Rollback de versão | migrações só avançam; rollback = restaurar backup anterior | IP | sem migração reversa |
| Observabilidade | logs com id de requisição e cliente em hash, segredos redigidos; auditoria encadeada (MACS) | IV | `log_message`, `redact`, `X-Request-Id` |
| Observabilidade | métricas exportáveis (Prometheus/OTel) e alertas | NI | só o resumo de consumo na API |
| Monitoramento | `/api/health` checa o banco (503 se indisponível); HEALTHCHECK no Dockerfile | VL | `test_health_reports_database_failure` |
| Gestão de incidentes | kill switch por usuário (MACS); runbook | IP | [SOLUCAO_DE_PROBLEMAS.md](SOLUCAO_DE_PROBLEMAS.md); sem plantão/alertas |
| Recuperação de desastres | backup + restore manuais | IP | sem cópia fora da máquina, sem RPO/RTO definidos |
| Segredos | chave mestra por variável de ambiente; chaves de API cifradas por usuário; nunca em log | VL | `vault.py`, `redact`, gitleaks |
| Segredos | rotação da chave mestra / KMS | NI | |
| Controle de custos | teto por execução/dia/mês, teto global do operador, preço desconhecido exige confirmação, verificação Azure limitada (5) e auditada | VL + CI | testes `test_global_*`, `test_manual_verify_calls…` |
| Controle de custos | conciliação com a fatura real do provedor | PE | nenhuma chamada real feita nesta fase |
| Provedores | contratos de requisição/resposta por família | SIM | simulador + fixtures; ver §4 |
| Limites operacionais | 64 conexões, corpo 64 KiB, timeout 15 s por conexão, limitador por cliente | IV | `app.py` |
| Compatibilidade | Python 3.10–3.13; Linux, Windows, macOS | CI | matriz do `ci.yml` (resultado por commit na seção 5) |

## 3. N-18 entre servidores — o que falta (sem simular garantia)

A garantia atual vem de `BEGIN IMMEDIATE` num **arquivo SQLite local**: serializa verificação+reserva entre
processos da mesma máquina. Para vários servidores, a mesma operação precisa de um banco compartilhado com:
(1) transação serializável ou `SELECT … FOR UPDATE` sobre uma linha de saldo por usuário e uma global;
(2) reservas com dono e **prazo** (servidores não conseguem verificar se o processo do outro está vivo);
(3) teste com dois servidores reais concorrendo. Nada disso existe: não há PostgreSQL disponível nesta fase.
Reservas de outra máquina hoje **nunca expiram sozinhas** (conservador: bloqueia gasto, não libera indevidamente).

## 4. Contratos de provedores

| Família | Campo de limite | Confirmado por | Situação |
|---|---|---|---|
| OpenAI | `max_completion_tokens` (+ `reasoning_effort`) | documentação oficial; contrato em `openai_contract.py` e `tests/test_openai_wire_contract.py` | SIM / PE (procedimento de validação real em VALIDACAO_REAL.md, não executado nesta fase) |
| Azure OpenAI | `max_tokens`; implantação que recusa (modelos de raciocínio) → refaz 1× com `max_completion_tokens` e memoriza | documentação Microsoft (parâmetro não suportado em modelos de raciocínio); stub HTTP local | SIM / PE |
| Azure AI Foundry | `max_tokens` (Model Inference API) | documentação | SIM / PE |
| Anthropic | `max_tokens` | documentação | SIM / PE |
| Gemini | `generationConfig.maxOutputTokens` | documentação; chave inválida = HTTP 400 `API_KEY_INVALID` (observado em 2026-11-28) | SIM / PE |
| DeepSeek, xAI | `max_tokens` (compatível OpenAI) | documentação | SIM / PE |

Simulador e stubs provam que o **adaptador** segue o contrato modelado; não provam o comportamento real do
provedor. A recusa 400 do Azure acontece na validação, antes de gerar tokens; a ausência de cobrança nesse caso não
foi verificada numa fatura (PE).

## 5. Testes realizados nesta rodada

Suíte completa local (Linux, Python 3.13), mutação dirigida, ruff, gitleaks, build do site, CI remota (Linux,
Windows, macOS × 3.10/3.13). Números exatos no relatório da rodada e na seção 0.2 de
[CONSOLIDACAO_PENDENCIAS.md](CONSOLIDACAO_PENDENCIAS.md).

## 6. Riscos residuais principais

1. Um único nó: falha de disco = indisponibilidade até restaurar backup.
2. Teto global não vale entre servidores (N-18).
3. Sem métricas/alertas: incidentes são descobertos por usuários ou por leitura de log.
4. Nenhum provedor validado com chamada real nesta fase (custo zero).
5. Feedback adversarial: defesa `adaptive_audit` (auditoria por amostragem + quarentena) existe e foi calibrada e medida só em SIMULAÇÃO (0 falsos positivos com juiz honesto após calibração); exige uma referência confiável e paga, não detecta ataque parcial tardio de forma confiável e não está ligada por padrão no servidor; critérios de ativação em docs/auditoria_extrema/RELATORIO_INTELIGENCIA_ADAPTATIVA.md.
6. Sem licença escolhida (ver [LICENCA.md](LICENCA.md)): bloqueia distribuição e contribuições externas.
