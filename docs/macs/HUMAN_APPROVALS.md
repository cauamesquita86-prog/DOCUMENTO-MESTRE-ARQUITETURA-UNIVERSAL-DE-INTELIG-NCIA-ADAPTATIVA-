# Aprovações humanas

- Criadas quando o motor devolve REQUIRE_APPROVAL (`request_approval`), com deduplicação pelo hash dos argumentos.
- **Vinculadas** à ferramenta, ao recurso e ao `args_hash`: uma aprovação para enviar o e-mail A não serve para o e-mail B.
- **Uso único** (`_consume` marca `usada`).
- **Expiram** (padrão 1 h, máximo 24 h); a leitura de uma vencida a marca `expirada`.
- **Revogáveis** pelo dono a qualquer momento; a parada de emergência revoga todas as pendentes.
- Só o dono decide (`decide_approval(actor="owner")`); outro ator → P0.
- Silêncio nunca é aprovação: sem decisão, a etapa fica `aguardando aprovação`.

Estados: `pendente`, `aprovada`, `negada`, `usada`, `revogada`, `expirada`.
Na tarefa de nível 2, o próprio plano exige uma aprovação (`relatorio.gerar` sobre `tarefa:<id>`) antes de executar.
