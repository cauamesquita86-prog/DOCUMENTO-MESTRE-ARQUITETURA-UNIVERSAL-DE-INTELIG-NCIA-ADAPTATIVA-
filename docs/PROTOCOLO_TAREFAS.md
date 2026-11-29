# Protocolo compartilhado de tarefas (proprietário · ChatGPT · Claude · GitHub · MAESTRO)

A **fonte única da verdade é a issue no GitHub** (modelo "Tarefa MAESTRO"). Assim nenhum contexto precisa ser
copiado entre ferramentas: todas leem e escrevem no mesmo lugar, e tudo fica rastreável pelo celular.

| Campo | Onde fica |
|---|---|
| Identificador | número da issue (`#N`) — citado em branch (`tarefa-N-...`), commits e PR (`Closes #N`) |
| Objetivo, contexto, arquivos, responsável, autorização, teto | formulário da issue |
| Estado | etiqueta/comentário: `aberta` → `em execução` → `aguardando proprietário` → `concluída` / `bloqueada` |
| Resultado e evidências | comentários: link do PR, link da execução do Actions (o workflow comenta sozinho se receber o nº da issue), relatórios |
| Erros e próxima ação | último comentário do executor |
| Histórico | a própria linha do tempo da issue + commits + execuções do Actions |

## Papéis e permissões (mínimas)

| Ator | Pode | Não pode |
|---|---|---|
| **Proprietário** | criar/aprovar tarefas, disparar workflows, cadastrar secrets, aprovar merge, decidir licença e gastos | — |
| **ChatGPT** | analisar, estruturar a tarefa e o critério de aceite; ler o repositório público e os relatórios | receber chaves; escrever no repositório (não há integração de escrita configurada) |
| **Claude (Claude Code na nuvem)** | ler issues, criar branch, alterar código, rodar testes, abrir PR, comentar; merge **só** se a issue autorizar | ler secrets; executar chamadas pagas sem autorização na issue |
| **GitHub Actions** | executar testes/benchmarks/validação; ler secrets **dentro do job**; comentar o resultado na issue | ser disparado por terceiros (só quem tem escrita no repositório) |
| **MAESTRO** | registrar execuções, custos e auditoria; gerar relatórios sem segredos | publicar dados fora da máquina/servidor onde roda |

## Fluxo pelo celular

1. **Estruturar (opcional, ChatGPT):** peça "estruture esta tarefa no formato do docs/PROTOCOLO_TAREFAS.md do
   repositório …" e copie o texto.
2. **Registrar:** GitHub (app ou navegador) → Issues → New issue → **Tarefa MAESTRO** → cole e marque a autorização.
3. **Executar código (Claude):** em claude.ai/code (navegador ou app Claude), abra uma sessão neste repositório e
   escreva: "Execute a issue #N conforme docs/PROTOCOLO_TAREFAS.md". O Claude trabalha na nuvem, roda os testes,
   abre o PR e comenta na issue.
4. **Executar testes/validação (Actions):** Actions → workflow → Run workflow → informe `issue = N`. O resultado é
   comentado na issue.
5. **Aprovar:** revise o PR e o CI no app do GitHub e faça o merge (ou autorize na issue).

## O que está comprovado e o que não está

* **Comprovado:** Claude Code na nuvem lendo o repositório, criando branches/commits, rodando testes, abrindo e
  integrando PRs (PRs #12 e #13 foram feitos assim); workflows do Actions comentando em issue (ver
  [ESTADO_OPERACIONAL_MAESTRO.md](ESTADO_OPERACIONAL_MAESTRO.md)).
* **Não comprovado daqui:** ChatGPT lendo o repositório — depende do conector GitHub do ChatGPT na sua conta (Configurações
  → Conectores/Apps). Sem ele, cole o link do arquivo ou o texto. A assinatura do ChatGPT **não** inclui crédito de
  API da OpenAI: usar a OpenAI **dentro** do MAESTRO exige uma chave de API paga à parte (platform.openai.com).
