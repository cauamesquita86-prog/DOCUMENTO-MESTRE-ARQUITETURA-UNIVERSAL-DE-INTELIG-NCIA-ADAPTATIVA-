# Workflows e planos

## Workflows

Fluxos salvos, editáveis, duplicáveis e reutilizáveis, com rastro de cada execução.

```json
{"max_steps": 12, "steps": [
  {"id": "rascunho", "type": "model", "target": "auto", "role": "redator", "prompt": "Escreva sobre {input}"},
  {"id": "revisao",  "type": "model", "target": {"credential_id": 1, "model": "gpt-4o-mini"},
   "prompt": "Revise. Se estiver bom, escreva APROVADO.\n{steps.rascunho}"},
  {"id": "checa", "type": "condition", "check": {"step": "revisao", "op": "contains", "value": "APROVADO"},
   "then": "humano", "else": "rascunho"},
  {"id": "humano", "type": "approval", "message": "Pode entregar?"},
  {"id": "fim", "type": "end"}]}
```

* Tipos: `model`, `condition` (`contains`, `not_contains`, `regex`, `equals`, `min_length`, `max_length`),
  `approval` (pausa até você aprovar/rejeitar na tela), `end`. Sem `next`/`then`/`else`, segue a ordem da lista.
* `{input}` e `{steps.<id>}` entram no prompt como **dados delimitados** (instruções dentro deles não são seguidas).
* `max_steps` (≤ 50) conta todas as etapas executadas: laços sempre terminam ("interrompida (limite de etapas)").
* Orçamento e confirmação de preço desconhecido valem a cada etapa; uma falha encerra a execução com o motivo.
* **Workflows não executam ações externas** (arquivos, rede, e-mail): só chamadas a modelos.

Limitações: execução síncrona (a requisição espera até a próxima aprovação ou o fim); sem agendamento; sem
etapas paralelas dentro do workflow (use planos ou equipes paralelas).

## Planos

1. **Propor:** o modelo de maior qualidade observada (ou o que você indicar) devolve um JSON de subtarefas com
   dependências.
2. **Validar:** 1–8 subtarefas, ids únicos, dependências existentes, **sem ciclos**. Plano inválido é rejeitado
   (não há "conserto" silencioso).
3. **Revisar:** a tela mostra o plano em JSON; você pode editar (a edição passa pela mesma validação).
4. **Executar:** níveis da ordenação topológica rodam em paralelo; cada subtarefa recebe os resultados de que depende
   (como dados); um consolidador integra tudo e lista lacunas e incertezas. Um plano só executa uma vez.
