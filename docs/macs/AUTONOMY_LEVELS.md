# Níveis de autonomia

| Nível | Nome | O que pode sem aprovação |
|---|---|---|
| 0 | observação | só ler/analisar; tarefas viram **somente plano**, nada é executado |
| 1 | assistido (padrão) | ler, analisar, organizar memória, preparar rascunhos e planos |
| 2 | autonomia limitada | + executar ações locais autorizadas e chamadas externas; o plano da tarefa precisa ser aprovado antes |
| 3 | autonomia avançada | como 2, e ao falhar uma etapa continua os ramos independentes (replaneja) |
| 4 | autonomia operacional | como 3, e repete automaticamente falhas transitórias (até `max_attempts`) |

## Categorias (código: `CATEGORIES`)
Formato: nível mínimo · aprovação padrão · aprovação obrigatória.
- `read`, `analyze`, `write_internal`: 0 · não · não
- `prepare`: 1 · não · não
- `execute`, `external_call`: 2 · não · não
- `modify_data`, `delete`, `send_external`, `publish`: 2 · **sim** · não (o usuário pode dispensar)
- `security_config`, `financial`, `purchase`, `irreversible`: 2 · **sim** · **sim** (nunca dispensável)
- `permissions_change`: o agente **nunca** pode (DENY sempre)

Nenhum nível dispensa: escopo da ferramenta, proibições do usuário, horários, limite por hora, parada de emergência.
