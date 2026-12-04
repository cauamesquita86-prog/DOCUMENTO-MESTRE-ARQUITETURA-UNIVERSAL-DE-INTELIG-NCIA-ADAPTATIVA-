/* MAESTRO Platform — internacionalização (pt-BR ⇄ en), centralizada neste arquivo.
 *
 * Idioma-fonte: português (o HTML, o JavaScript e as mensagens do servidor são escritos em pt-BR). Este módulo traduz
 * SÓ A APRESENTAÇÃO: nós de texto e os atributos placeholder/title/aria-label, inclusive o que platform.js insere depois
 * (MutationObserver) e os textos de confirm()/prompt()/alert(). Identificadores, valores de formulário, dados enviados à
 * API, códigos de estado guardados, diffs e saídas de ferramentas (<pre>, <code>, <textarea> editados) NÃO são tocados.
 * O texto original de cada nó fica guardado, então a troca de idioma funciona nos dois sentidos sem recarregar.
 *
 * Como funciona a busca: 1) tradução exata; 2) "Erro: X" → "Error: " + tradução de X; 3) padrões com variáveis;
 * 4) texto composto por " · " → cada parte é traduzida. O que não estiver no dicionário aparece em português (nunca em
 * branco) — os testes verificam que todo texto fixo da interface tem tradução.
 */
(function () {
  "use strict";
  const KEY = "maestro.lang";
  const LANGS = { "pt-BR": "Português (Brasil)", en: "English" };

  const EN = {
    // -- Demonstrações gratuitas -------------------------------------------------------------------------------
    "Demonstrações": "Demos", "Demonstrações gratuitas": "Free demos", "Organização": "Organization",
    "Duração (minutos)": "Duration (minutes)", "Teto de operações": "Operation cap", "Pacote da demonstração (JSON)": "Demo package (JSON)",
    "Criar demonstração": "Create demo",
    "Prepare uma demonstração para uma organização e envie o convite. O relógio começa quando o convite é usado. A conta de demonstração é isolada, não usa chaves nem faz chamadas pagas e é apagada ao fim. Benefícios só podem ser estimados, simulados ou medidos (com fonte).": "Prepare a demo for an organization and send the invitation. The clock starts when the invitation is used. The demo account is isolated, uses no keys, makes no paid calls and is deleted at the end. Benefits can only be estimated, simulated or measured (with a source).",
    // -- Centro de Autonomia (MACS) -------------------------------------------------------------------------------
    "Aprovações pendentes": "Pending approvals", "Autonomia": "Autonomy", "Centro de Autonomia": "Autonomy Center",
    "Comando": "Command", "Diga o que o MAESTRO pode ou não pode fazer": "Tell MAESTRO what it may or may not do",
    "Ex.: Pesquise a porta do servidor e faça um relatório": "E.g.: Look up the server port and write a report",
    "Ex.: Pode preparar e-mails, mas nunca enviá-los sem minha autorização.": "E.g.: You may prepare e-mails, but never send them without my authorization.",
    "Ferramentas": "Tools", "Histórico de autonomia": "Autonomy history", "Interpretar": "Interpret", "Nova tarefa": "New task",
    "Nível": "Level", "Nível de autonomia": "Autonomy level", "Parar tudo (emergência)": "Stop everything (emergency)",
    "Permissões atuais": "Current permissions", "Planejar": "Plan", "Projeto de memória": "Memory project",
    "Retomar após emergência": "Resume after emergency", "Salvar nível": "Save level", "Tarefas": "Tasks",
    "Você define o que o MAESTRO pode fazer sozinho. Pensar e propor não é permissão: toda ferramenta passa pelo motor de permissões na hora de executar. Restrições valem na hora; ampliações pedem confirmação.": "You decide what MAESTRO may do on its own. Thinking and proposing are not permission: every tool goes through the permission engine at execution time. Restrictions apply immediately; expansions require confirmation.",
    // -- estrutura e navegação ----------------------------------------------------------------------------------
    "Pular para o conteúdo": "Skip to content", "Seções": "Sections", "Painel": "Dashboard", "Conexões": "Connections",
    "Modelos": "Models", "Orquestrador": "Orchestrator", "Equipes": "Teams", "Planos": "Plans", "Workflows": "Workflows",
    "Memória": "Memory", "Consumo": "Usage", "Histórico": "History", "Validação": "Validation", "Operação": "Operations",
    "Conta": "Account", "Limitações": "Limitations", "Sair": "Sign out",
    "Simulador local ativo.": "Local simulator active.",
    "Conexões marcadas “SIMULADOR” usam um servidor falso nesta máquina: as respostas não vêm de nenhuma IA real. Use-as só para conhecer a interface.":
      "Connections marked “SIMULATOR” use a fake server on this machine: the answers do not come from any real AI. Use them only to explore the interface.",
    // -- entrada ------------------------------------------------------------------------------------------------
    "Uma interface para coordenar várias IAs": "One interface to coordinate several AI models",
    "Conecte suas próprias chaves de API (OpenAI, Anthropic, Google Gemini, DeepSeek, xAI), escolha modelos e execute a mesma tarefa em vários deles: individualmente, em paralelo, em sequência, com revisão cruzada ou consolidação.":
      "Connect your own API keys (OpenAI, Anthropic, Google Gemini, DeepSeek, xAI), choose models and run the same task on several of them: individually, in parallel, in sequence, with cross-review or consolidation.",
    "Entrar": "Sign in", "E-mail": "Email", "Senha": "Password", "Código 2FA (se ativado)": "2FA code (if enabled)",
    "Criar conta": "Create account", "Senha (mín. 10 caracteres)": "Password (min. 10 characters)",
    // -- primeiros passos ---------------------------------------------------------------------------------------
    "Primeiros passos": "Getting started", "Crie uma": "Create an", "chave de API": "API key",
    "no console de um provedor (veja a lista em Conexões; assinatura de chat não serve).":
      "in a provider's console (see the list under Connections; a chat subscription does not work).",
    "Em": "In", ", escolha o provedor, cole a chave e clique em": ", choose the provider, paste the key and click",
    "Conectar e testar": "Connect and test", "Repita com um segundo provedor para usar vários modelos juntos.":
      "Repeat with a second provider to use several models together.",
    ", cadastre o preço do seu contrato (opcional) para o MAESTRO estimar custos.":
      ", enter the price from your contract (optional) so MAESTRO can estimate costs.",
    "No": "In the", ", marque modelos e execute — ou escolha": ", select models and run — or choose", "Automático": "Automatic",
    "Sem chaves ainda? Inicie com": "No keys yet? Start with",
    "para conhecer a interface (respostas falsas, rotuladas).": "to explore the interface (fake answers, clearly labeled).",
    // -- conexões -----------------------------------------------------------------------------------------------
    "Conexões (BYOK)": "Connections (BYOK)",
    "A chave é cifrada no servidor e nunca volta ao navegador; só os 4 últimos caracteres aparecem. Assinaturas de chat (ex.: ChatGPT Plus) não dão acesso à API: é preciso uma chave de API do provedor.":
      "The key is encrypted on the server and never sent back to the browser; only the last 4 characters are shown. Chat subscriptions (e.g. ChatGPT Plus) do not grant API access: you need an API key from the provider.",
    "Provedor": "Provider", "Nome": "Name", "Chave de API": "API key",
    "Ponto de extremidade do recurso Azure": "Azure resource endpoint", "https://meu-recurso.openai.azure.com": "https://my-resource.openai.azure.com",
    "Implantações (opcional, separadas por vírgula)": "Deployments (optional, comma-separated)",
    "gpt-4o-mini, meu-modelo": "gpt-4o-mini, my-model", "usar simulador local": "use local simulator",
    "Conectar Microsoft Azure (Azure OpenAI e Azure AI Foundry)": "Connect Microsoft Azure (Azure OpenAI and Azure AI Foundry)",
    "Escolha como prefere conectar. Em nenhuma das opções é preciso informar IP ou porta.":
      "Choose how you prefer to connect. Neither option requires an IP address or port.",
    "Modalidade de conexão Azure": "Azure connection mode",
    "Conectar automaticamente com Microsoft": "Connect automatically with Microsoft",
    "Configurar conexão manualmente": "Configure the connection manually", "Automática:": "Automatic:",
    "entre com sua conta Microsoft; o MAESTRO encontra seus recursos e o que está implantado neles, testa e conecta. O catálogo é atualizado sempre que você toca em Descobrir.":
      "sign in with your Microsoft account; MAESTRO finds your resources and what is deployed in them, tests and connects. The catalog is refreshed whenever you tap Discover.",
    "Entrar com a Microsoft": "Sign in with Microsoft", "Descobrir recursos e atualizar catálogo": "Discover resources and refresh catalog",
    "Desconectar conta Microsoft": "Disconnect Microsoft account", "Manual:": "Manual:",
    "no Portal Azure, abra o recurso →": "in the Azure Portal, open the resource →",
    "Chaves e Ponto de Extremidade": "Keys and Endpoint", "e copie os dados.": "and copy the values.",
    "Serviço": "Service", "Nome da conexão": "Connection name", "Ponto de extremidade": "Endpoint", "Chave do recurso": "Resource key",
    "Implantação(ões)": "Deployment(s)", "nome da sua implantação (obrigatório no Foundry)": "your deployment name (required for Foundry)",
    "testar cada implantação agora (1 token; custo ínfimo)": "test each deployment now (1 token; negligible cost)",
    "Validar e conectar": "Validate and connect",
    // -- modelos e preços ---------------------------------------------------------------------------------------
    "Lista vinda da API de cada provedor. Preços não são inventados: cadastre o preço do seu contrato para o MAESTRO estimar custos. Campos vazios = desconhecido.":
      "List returned by each provider's API. Prices are never invented: enter your contract price so MAESTRO can estimate costs. Empty fields = unknown.",
    "Modelo": "Model", "US$ / 1M tokens entrada": "US$ / 1M input tokens", "US$ / 1M tokens saída": "US$ / 1M output tokens",
    "Salvar preço": "Save price",
    // -- orquestrador -------------------------------------------------------------------------------------------
    "Modo": "Mode", "Individual — um modelo": "Single — one model",
    "Paralelo — mesma tarefa, vários modelos, comparação": "Parallel — same task, several models, comparison",
    "Sequencial — cada etapa recebe a anterior": "Sequential — each step receives the previous one",
    "Revisão cruzada — modelos criticam uns aos outros": "Cross-review — models critique each other",
    "Consolidação — paralelo + síntese com divergências": "Consolidation — parallel + synthesis with disagreements",
    "Equipe salva": "Saved team", "Automático — o roteador escolhe os modelos": "Automatic — the router picks the models",
    "Estratégia": "Strategy", "Quantos modelos": "How many models", "Depois": "Then", "consolidar": "consolidate",
    "comparar": "compare", "revisão cruzada": "cross-review", "só o melhor": "best only", "Especialidade (opcional)": "Specialty (optional)",
    "ex.: codigo": "e.g. code",
    "Testa cada modelo algumas vezes antes de confiar no ranking. Custa chamadas extras.":
      "Tries each model a few times before trusting the ranking. Costs extra calls.",
    "Explorar modelos pouco usados (mín. de chamadas, 0 = não)": "Explore rarely used models (min. calls, 0 = no)",
    "Modelos com poucas notas recebem bônus e são experimentados; com notas suficientes vence quem acerta mais. Avalie respostas com 👍/👎.":
      "Models with few ratings get a bonus and are tried; with enough ratings the most accurate one wins. Rate answers with 👍/👎.",
    "aprender com as minhas notas (UCB)": "learn from my ratings (UCB)", "Modelos (marque e, se quiser, dê um papel)": "Models (select and optionally give a role)",
    "Equipe": "Team", "Consolidador (opcional)": "Consolidator (optional)", "Projeto (memória)": "Project (memory)", "nenhum": "none",
    "consultar memória": "use memory", "guardar resultado": "save result", "Tarefa": "Task",
    "Quanto é 17 * 23 + 4? Explique em uma frase.": "What is 17 * 23 + 4? Explain in one sentence.",
    "Máx. tokens de saída": "Max. output tokens", "aceito executar modelos sem preço cadastrado": "I accept running models without a registered price",
    "Executar": "Run",
    // -- equipes, planos, workflows -----------------------------------------------------------------------------
    "Monte a equipe marcando modelos e papéis no Orquestrador acima, depois salve aqui.":
      "Build the team by selecting models and roles in the Orchestrator above, then save it here.",
    "Equipe de pesquisa": "Research team", "Fluxo": "Flow", "sequencial": "sequential", "paralelo": "parallel",
    "Salvar equipe com os modelos marcados": "Save team with the selected models",
    "Planos (divisão automática de tarefas)": "Plans (automatic task breakdown)",
    "Um modelo propõe subtarefas e dependências; o MAESTRO valida (sem ciclos, até 8 subtarefas) e você revisa/edita antes de executar. Independentes rodam em paralelo; dependentes recebem os resultados anteriores.":
      "A model proposes subtasks and dependencies; MAESTRO validates them (no cycles, up to 8 subtasks) and you review/edit before running. Independent subtasks run in parallel; dependent ones receive the earlier results.",
    "Objetivo": "Goal", "aceito modelos sem preço cadastrado": "I accept models without a registered price", "Propor plano": "Propose plan",
    "Etapas de modelo, condições (contém, regex, tamanho), aprovações humanas e laços com limite de etapas. Workflows não executam ações externas: só chamadas a modelos. Especificação em JSON (veja docs/WORKFLOWS.md).":
      "Model steps, conditions (contains, regex, length), human approvals and loops with a step limit. Workflows perform no external actions: only model calls. JSON specification (see docs/WORKFLOWS.md).",
    "Especificação (JSON)": "Specification (JSON)", "Carregar exemplo": "Load example", "Salvar workflow": "Save workflow",
    "Rascunho e revisão": "Draft and review",
    // -- projetos e memória -------------------------------------------------------------------------------------
    "Projetos e memória": "Projects and memory",
    "Memória separada por projeto e por usuário. Nada é guardado sem você pedir; só os trechos mais relevantes são enviados ao modelo, marcados como dados.":
      "Memory is separated per project and per user. Nothing is stored unless you ask; only the most relevant excerpts are sent to the model, marked as data.",
    "Novo projeto": "New project", "Retenção (dias, opcional)": "Retention (days, optional)", "Criar": "Create", "Projeto": "Project",
    "Nota": "Note", "Guardar nota": "Save note",
    // -- consumo ------------------------------------------------------------------------------------------------
    "Consumo e orçamento": "Usage and budget", "Por execução (US$)": "Per run (US$)", "Diário (US$)": "Daily (US$)",
    "Mensal (US$)": "Monthly (US$)", "pedir confirmação quando o preço for desconhecido": "ask for confirmation when the price is unknown",
    "Salvar limites": "Save limits",
    // -- MAVE ---------------------------------------------------------------------------------------------------
    "Validação Autônoma (MAVE)": "Autonomous Validation (MAVE)",
    "Cadastre um projeto, escreva o que quer validar e acompanhe. O MAVE descobre a arquitetura, planeja, executa, corrige o que você autorizar, repete e entrega um relatório com evidências. Cada resultado mostra o nível de prova (estático, local, simulado, real, operacional):":
      "Register a project, describe what to validate and follow along. MAVE discovers the architecture, plans, runs, fixes what you authorize, repeats and delivers an evidence-based report. Each result shows its level of proof (static, local, simulated, real, operational):",
    "simulação nunca conta como real": "simulation never counts as real",
    "Tudo aqui vem das execuções registradas; nada é estimado.": "Everything here comes from recorded runs; nothing is estimated.",
    "Atualizar painel": "Refresh dashboard", "Alertas": "Alerts", "Alertas do MAVE": "MAVE alerts", "Projetos": "Projects",
    "Propostas aguardando sua decisão": "Proposals awaiting your decision", "Decisões tomadas": "Decisions made",
    "Integrações (conexões de provedores)": "Integrations (provider connections)", "Origem": "Source",
    "https://github.com/organizacao/projeto  ·  ou: maestro": "https://github.com/organization/project  ·  or: maestro",
    "Orçamento para serviços pagos (US$)": "Budget for paid services (US$)",
    "permitir executar o código e os testes do projeto (ambiente isolado)": "allow running the project's code and tests (isolated environment)",
    "permitir correções automáticas seguras (nunca em testes; nada é enviado ao repositório)":
      "allow safe automatic fixes (never in tests; nothing is pushed to the repository)",
    "permitir acesso à internet (ex.: auditoria de dependências)": "allow internet access (e.g. dependency audit)",
    "permitir instalar dependências (em ambiente isolado; nunca no sistema)": "allow installing dependencies (in an isolated environment; never system-wide)",
    "Máximo de arquivos por correção automática (acima disso vira proposta)": "Maximum files per automatic fix (above this it becomes a proposal)",
    "Indisponível nesta versão: commit/PR/escrita no repositório remoto e implantação — as correções ficam como diff no relatório.":
      "Not available in this version: commit/PR/writing to the remote repository and deployment — fixes stay as a diff in the report.",
    "Cadastrar projeto": "Register project", "Credencial (nome)": "Credential (name)", "GIT_TOKEN ou TRADW_API_KEY": "GIT_TOKEN or TRADW_API_KEY",
    "Valor": "Value", "Guardar cifrada": "Store encrypted", "Validar": "Validate", "O que validar": "What to validate",
    "Validar tudo: estrutura, testes, segurança, dependências e desempenho": "Validate everything: structure, tests, security, dependencies and performance",
    "Iniciar validação": "Start validation", "Execuções": "Runs", "Memória técnica": "Technical memory",
    "O que o MAVE aprendeu por projeto, com tipo e confiança. Nunca é aplicado automaticamente; você pode invalidar registros.":
      "What MAVE learned per project, with type and confidence. It is never applied automatically; you can invalidate records.",
    "Ver": "View",
    // -- operação e conta ---------------------------------------------------------------------------------------
    "Saúde do serviço, alertas, execuções em andamento e o registro de auditoria da sua conta. Testes, benchmarks e a validação com provedores reais rodam na nuvem pelo GitHub Actions — veja":
      "Service health, alerts, running jobs and your account's audit log. Tests, benchmarks and validation with real providers run in the cloud through GitHub Actions — see",
    "Atualizar": "Refresh", "Execuções em andamento": "Running jobs", "Auditoria (últimos 50 eventos)": "Audit (last 50 events)",
    "Conta e segurança": "Account and security", "Trocar senha": "Change password", "Senha atual": "Current password",
    "Nova senha": "New password", "Trocar (encerra todas as sessões)": "Change (signs out all sessions)",
    "Verificação em dois fatores": "Two-factor authentication", "Gerar segredo": "Generate secret", "Código": "Code", "Ativar": "Enable",
    "Dados": "Data", "Sair de todos os dispositivos": "Sign out of all devices", "Exportar meus dados (JSON, sem chaves)": "Export my data (JSON, without keys)",
    "Excluir conta — confirme a senha": "Delete account — confirm your password", "Excluir conta e todos os dados": "Delete account and all data",
    "Limitações conhecidas": "Known limitations",
    "Cancelar interrompe o recebimento da resposta; não há garantia de que o provedor parou de processar (e cobrar).":
      "Cancel stops receiving the answer; there is no guarantee that the provider stopped processing (and charging).",
    "Execuções em segundo plano vivem no processo: se o MAESTRO for fechado, a execução de orquestração em andamento se perde (o que já terminou fica no histórico); workflows ficam \"interrompidos\" e podem ser retomados.":
      "Background runs live in the process: if MAESTRO is closed, the orchestration run in progress is lost (what already finished stays in the history); workflows become \"interrupted\" and can be resumed.",
    "Qualidade \"observada\" vem só das suas notas (👍/👎); sem notas, a qualidade é desconhecida e vale neutra no roteador.":
      "\"Observed\" quality comes only from your ratings (👍/👎); without ratings, quality is unknown and treated as neutral by the router.",
    "Recuperação de senha é pelo terminal da máquina (": "Password recovery is done in the machine's terminal (", "): não há e-mail.": "): there is no email.",
    "Integração com provedores reais depende das suas chaves; o simulador não é IA.": "Integration with real providers depends on your keys; the simulator is not AI.",
    "Organizações, papéis e planos pagos: não implementados.": "Organizations, roles and paid plans: not implemented.",
    // -- textos gerados por platform.js -------------------------------------------------------------------------
    "Nada ainda.": "Nothing yet.", "Sem alertas.": "No alerts.", "tipo": "type", "estado": "status", "início": "start", "Cancelar": "Cancel",
    "quando": "when", "evento": "event", "projeto": "project", "origem": "source", "Remover": "Remove", "todos os projetos": "all projects",
    "credencial": "credential", "uso": "scope", "Revogar": "Revoke", "Relatório": "Report", "Ver relatório": "View report",
    "verificação": "check", "arquivos": "files", "motivo": "reason", "Ver diff e impacto": "View diff and impact", "Aprovar": "Approve",
    "Rejeitar": "Reject", "Nenhuma proposta pendente.": "No pending proposals.", "decisão": "decision", "Nenhuma decisão registrada.": "No decisions recorded.",
    "provedor": "provider", "conexão": "connection", "Nenhuma conexão de provedor cadastrada.": "No provider connection registered.",
    "nível de prova": "level of proof", "detalhe": "detail", "Incerteza:": "Uncertainty:",
    "Arquitetura (do código, com origem rastreável)": "Architecture (from the code, with traceable origin)",
    "Outras linguagens (leitura textual, não AST)": "Other languages (textual reading, not AST)",
    "Ecossistemas de dependências": "Dependency ecosystems", "gravidade": "severity", "achado": "finding", "evidência": "evidence",
    "como resolver": "how to fix", "Diagnóstico (hipóteses com evidência — não são fatos confirmados)": "Diagnosis (hypotheses with evidence — not confirmed facts)",
    "problema": "problem", "causa provável": "probable cause", "confiança": "confidence", "testes afetados": "affected tests", "Correções": "Fixes",
    "Aprovar só estes arquivos": "Approve these files only", "Pendências": "Pending items", "Baixar relatório (JSON)": "Download report (JSON)",
    "registro": "record", "vezes": "times", "Invalidar": "Invalidate",
    "Marcar este registro da memória como obsoleto? Ele deixa de ser mostrado como contexto.":
      "Mark this memory record as obsolete? It will no longer be shown as context.",
    "nome": "name", "chave": "key", "modelos": "models", "Testar": "Test", "Trocar chave": "Replace key", "recurso": "resource", "região": "region",
    "Desconectar a conta Microsoft? As conexões já cadastradas continuam; para cortar o acesso de vez, revogue também em myapplications.microsoft.com.":
      "Disconnect the Microsoft account? Existing connections remain; to cut access completely, also revoke it at myapplications.microsoft.com.",
    "modelo": "model", "contexto (tokens)": "context (tokens)", "saída máx.": "max. output", "Conecte um provedor para ver os modelos.": "Connect a provider to see the models.",
    "Enviando…": "Sending…", "Modelos sem preço cadastrado:": "Models without a registered price:",
    "Executar mesmo assim (custo desconhecido)": "Run anyway (unknown cost)", "Cancelar execução": "Cancel run",
    "Respostas chegando ao vivo. Cancelar interrompe o recebimento; o provedor pode ainda cobrar o que já processou.":
      "Answers arriving live. Cancel stops receiving; the provider may still charge for what it already processed.",
    "pontuação": "score", "Excluídos:": "Excluded:", "Memória usada:": "Memory used:", "Subtarefas com falha:": "Failed subtasks:",
    "Esta resposta foi boa? (alimenta o roteador)": "Was this answer good? (feeds the router)", "Comparação automática (sem IA)": "Automatic comparison (no AI)",
    "similaridade": "similarity", "números só em A": "numbers only in A", "números só em B": "numbers only in B", "Revisão cruzada": "Cross-review",
    "Consolidação": "Consolidation", "Baixar resultado (.md)": "Download result (.md)", "equipe": "team", "fluxo": "flow", "chamadas": "calls",
    "ok": "ok", "falhas": "failures", "tokens entrada": "input tokens", "tokens saída": "output tokens", "modo": "mode", "tarefa": "task", "Abrir": "Open",
    "Pedindo um plano ao modelo de maior qualidade observada…": "Asking the model with the highest observed quality for a plan…",
    "Aprovar e executar": "Approve and run", "Revise ou edite (as edições passam pela mesma validação) e aprove.":
      "Review or edit (edits go through the same validation) and approve.",
    "workflow": "workflow",
    "Algum modelo pode não ter preço cadastrado (custo desconhecido).\nOK = executar mesmo assim · Cancelar = só executar se todos tiverem preço":
      "Some model may not have a registered price (unknown cost).\nOK = run anyway · Cancel = run only if all have a price",
    "Editar": "Edit", "Duplicar": "Duplicate", "Execuções de workflows": "Workflow runs", "Retomar": "Resume", "itens": "items",
    "Ver memória": "View memory", "Apagar": "Delete", "Excluir a conta e TODOS os dados? Não há como desfazer.": "Delete the account and ALL data? This cannot be undone.",
    "autorizações": "permissions", "andamento": "progress", "versão": "version", "resultados": "results", "ações": "actions", "resultado": "result",
    "local": "location", "memória": "memory", "implantações": "deployments", "latência média": "mean latency", "retenção": "retention",
    "última validação": "last validation", "nunca validado": "never validated", "só análise": "analysis only", "executar": "run",
    "internet": "internet", "instalar dependências": "install dependencies", "orçamento": "budget", "último uso": "last used", "nunca": "never",
    "objetivo": "goal", "# ": "# ", "última execução": "last run", "Ver diff": "View diff", "papel": "role", "notas": "ratings",
    "Nenhuma conexão.": "No connections.", "sem git": "no git", "desconhecido": "unknown", "sim": "yes", "não": "no",
    "Execução": "Run", "Versão": "Version", "Ambiente": "Environment", "Banco de dados": "Database", "íntegro": "healthy", "PROBLEMA": "PROBLEM",
    "Chaves ilegíveis": "Unreadable keys", "Em andamento": "Running", "Falhas 24 h": "Failures 24 h", "Sessões ativas": "Active sessions",
    "nenhuma": "none", "Conexões ativas": "Active connections", "Modelos acessíveis": "Available models", "Gasto 24 h (calculado)": "Spend 24 h (calculated)",
    "Projetos ": "Projects ", "Execuções ": "Runs ", "Hipóteses (últimas execuções)": "Hypotheses (latest runs)", "Propostas pendentes": "Pending proposals",
    "nuvem (Codespaces)": "cloud (Codespaces)", "nuvem (Actions)": "cloud (Actions)",
    "Proposta rejeitada e registrada.": "Proposal rejected and recorded.",
    "Aprovar esta correção? Ela será aplicada SOMENTE aos arquivos da proposta, numa nova execução, com reverificação, regressão e reversão automática se algo piorar.":
      "Approve this fix? It will be applied ONLY to the files in the proposal, in a new run, with re-verification, regression tests and automatic rollback if anything gets worse.",
    "Rejeitar esta proposta? Nada será alterado e a rejeição fica registrada na memória do projeto.":
      "Reject this proposal? Nothing will be changed and the rejection is recorded in the project's memory.",
    "Idioma": "Language", "Erro:": "Error:", "Workflows de exemplo": "Example workflows",
    // -- estados e rótulos do motor (só exibição; os dados guardados continuam iguais) -------------------------
    "APROVADO COM EVIDÊNCIA REAL": "PASSED WITH REAL EVIDENCE", "APROVADO EM SIMULAÇÃO": "PASSED IN SIMULATION",
    "APROVADO EM TESTE LOCAL": "PASSED IN LOCAL TEST", "REPROVADO": "FAILED", "INCOMPLETO": "INCOMPLETE",
    "AGUARDANDO CREDENCIAL": "AWAITING CREDENTIAL", "AGUARDANDO AUTORIZAÇÃO": "AWAITING AUTHORIZATION",
    "BLOQUEADO POR DEPENDÊNCIA EXTERNA": "BLOCKED BY EXTERNAL DEPENDENCY", "NÃO TESTADO": "NOT TESTED",
    "APROVADA": "APPROVED", "PARCIALMENTE VALIDADA": "PARTIALLY VALIDATED", "REPROVADA": "REJECTED", "REVERTIDA": "ROLLED BACK",
    "INCONCLUSIVA": "INCONCLUSIVE", "NÃO EXECUTADA": "NOT EXECUTED", "EM VERIFICAÇÃO": "UNDER VERIFICATION",
    "HIPÓTESE": "HYPOTHESIS", "INCONCLUSIVO": "INCONCLUSIVE", "1. análise estática": "1. static analysis", "2. teste local": "2. local test",
    "3. teste simulado": "3. simulated test", "4. teste de integração real": "4. real integration test", "5. validação operacional": "5. operational validation",
    "na fila": "queued", "executando": "running", "concluída": "completed", "concluída com divergências": "completed with discrepancies",
    "falhou": "failed", "cancelada": "cancelled", "aguardando aprovação": "awaiting approval", "interrompido": "interrupted", "interrompida": "interrupted",
    "conectada": "connected", "erro": "error", "alta": "high", "média": "medium", "baixa": "low", "nenhuma ": "none ",
    "aprovar": "approve", "rejeitar": "reject", "hipótese": "hypothesis", "confirmado neste projeto": "confirmed in this project",
    "estratégia rejeitada": "rejected strategy", "decisão humana": "human decision", "padrão recorrente (não confirmado)": "recurring pattern (not confirmed)",
    "ativo": "active", "obsoleto": "obsolete", "estático": "static", "dinâmico": "dynamic",
    "endereço oficial": "official endpoint", "endereço próprio (não conta como real)": "custom endpoint (does not count as real)",
    // -- títulos e detalhes das verificações do MAVE (gerados pelo motor em pt-BR; só a exibição muda) -----------
    "Todos os arquivos Python compilam": "All Python files compile", "Arquivos de configuração JSON válidos": "Valid JSON configuration files",
    "Análise estática (ruff, regras do projeto)": "Static analysis (ruff, project rules)",
    "Erros reais de código (ruff, regras conservadoras: projeto sem config. de lint)": "Real code errors (ruff, conservative rules: project has no lint config)",
    "Nenhum segredo com formato conhecido no código": "No secret with a known format in the code", "Arquivos .env não versionados": ".env files not committed",
    "Dependências sem vulnerabilidades conhecidas (pip-audit)": "Dependencies without known vulnerabilities (pip-audit)",
    "Dependências declaradas disponíveis no ambiente": "Declared dependencies available in the environment",
    "Suíte de testes existente (pytest)": "Existing test suite (pytest)", "Suíte de testes existente (npm test)": "Existing test suite (npm test)",
    "Suíte de testes existente": "Existing test suite", "Tempo da suíte de testes (desempenho)": "Test suite duration (performance)",
    "Servidor: iniciar, usar, encerrar, reiniciar, persistência": "Server: start, use, stop, restart, persistence",
    "Interface no navegador (desktop e celular)": "Browser interface (desktop and mobile)",
    "Serviço declarado inicia e responde às rotas": "Declared service starts and answers its routes", "Serviço web/API responde": "Web service/API responds",
    "5+2 adaptadores e cenários multimodelo A–G contra simulador": "5+2 adapters and multi-model scenarios A–G against the simulator",
    "Provedores reais com as conexões da sua conta (teto de gasto)": "Real providers with your account's connections (spending cap)",
    "Integrações externas do projeto com credenciais reais": "Project's external integrations with real credentials",
    "comando não executou": "command did not run", "execução interrompida (tempo ou cancelamento)": "run interrupted (timeout or cancellation)",
    "nenhum resultado de teste": "no test results", "sem apontamentos": "no findings", "nenhuma vulnerabilidade conhecida": "no known vulnerabilities",
    "a ferramenta não conseguiu analisar as dependências (ver evidência)": "the tool could not analyze the dependencies (see evidence)",
    "ciclo completo aprovado": "full cycle passed", "nenhum arquivo JSON no projeto": "no JSON files in the project", "nenhuma ocorrência": "no occurrences",
    "o projeto não autorizou executar o próprio código (permitir execução)": "the project did not authorize running its own code (allow execution)",
    "requer acesso à internet (não autorizado neste projeto)": "requires internet access (not authorized for this project)",
    "orçamento do projeto esgotado nesta execução": "project budget exhausted in this run", "evidência inconsistente (hash)": "inconsistent evidence (hash)",
    "a suíte de testes não executou": "the test suite did not run", "sem conexões reais de provedor nesta conta": "no real provider connections in this account",
    "nenhuma conexão REAL cadastrada (só simulador ou nenhuma)": "no REAL connection registered (simulator only, or none)",
    "verificação desconhecida": "unknown check", "serviço respondeu": "service responded", "a verificação não pôde ser repetida": "the check could not be repeated",
    "o problema não diminuiu após a correção": "the problem did not decrease after the fix", "a correção causou regressão": "the fix caused a regression",
    "melhorou, mas sem regressão executável que comprove o restante do comportamento": "improved, but no runnable regression test proves the rest of the behavior",
    "problema resolvido e regressão aprovada": "problem solved and regression tests passed",
    "nenhum arquivo elegível dentro das regras de segurança": "no eligible file within the safety rules",
    "o projeto não declara como iniciar o serviço (crie maestro-validate.json com start, health e routes)":
      "the project does not declare how to start the service (create maestro-validate.json with start, health and routes)",
    "o projeto não declara testes de integração real executáveis com segurança (declare em maestro-validate.json → real_tests)":
      "the project declares no real integration tests that can run safely (declare them in maestro-validate.json → real_tests)",
    "a ferramenta conclui sem apontamentos/erros": "the tool finishes without findings/errors", "execução local termina com sucesso verificado na saída":
      "local run finishes with success verified in its output", "todas as verificações do simulador aprovadas": "all simulator checks passed",
    "chamada real concluída com evidência do provedor": "real call completed with evidence from the provider",
    "operação comprovada no ambiente autorizado": "operation proven in the authorized environment",
    // -- servidor: dicas, notas, alertas ------------------------------------------------------------------------
    "chave de API da OpenAI Platform": "API key from the OpenAI Platform", "chave de API do Anthropic Console": "API key from the Anthropic Console",
    "chave de API do Google AI Studio": "API key from Google AI Studio", "chave de API da DeepSeek Platform": "API key from the DeepSeek Platform",
    "chave de API do xAI Console": "API key from the xAI Console",
    "chave do recurso Azure OpenAI (Portal Azure → recurso → Chaves e Ponto de Extremidade)": "Azure OpenAI resource key (Azure Portal → resource → Keys and Endpoint)",
    "chave do recurso Azure AI Foundry / AI Services (Portal Azure → recurso → Chaves e Ponto de Extremidade)":
      "Azure AI Foundry / AI Services resource key (Azure Portal → resource → Keys and Endpoint)",
    "credencial recusada": "credential rejected", "a chave foi recusada ao chamar a implantação": "the key was rejected when calling the deployment",
    "Login Microsoft não configurado neste servidor (veja docs/AZURE_INTEGRATION.md). Use a opção 2.":
      "Microsoft sign-in is not configured on this server (see docs/AZURE_INTEGRATION.md). Use option 2.",
    "custos calculados com preços cadastrados pelo usuário; chamadas sem preço contam 0 aqui": "costs calculated with prices entered by the user; calls without a price count as 0 here",
    "custo calculado com tokens do provedor × preço cadastrado; não é a fatura": "cost calculated from provider tokens × registered price; this is not the invoice",
    "há conexões não conectadas (veja Conexões → Testar)": "some connections are not connected (see Connections → Test)",
    "banco de dados com problema de integridade: rode platform-admin check": "database integrity problem: run platform-admin check",
    "Última execução": "Last run", "execução": "run", "corrigir": "fix", "saída detalhada": "detailed output",
    "[verificação interna]": "[internal check]",
    "só importações estáticas; importações dinâmicas e chamadas não são mapeadas": "static imports only; dynamic imports and calls are not mapped",
    "leitura textual: reflexão, injeção de dependência, aliases (tsconfig paths, bundler), código gerado e importações com caminho calculado não viram dependência confirmada":
      "textual reading: reflection, dependency injection, aliases (tsconfig paths, bundler), generated code and imports with computed paths never become confirmed dependencies",
    "textual (padrões por linguagem, não AST)": "textual (per-language patterns, not AST)",
    "resolução real de versões (exige a ferramenta de cada ecossistema)": "actual version resolution (requires each ecosystem's own tool)",
    "vulnerabilidades fora de Python (exige npm audit / cargo audit / dotnet list --vulnerable, que consultam a internet)":
      "vulnerabilities outside Python (requires npm audit / cargo audit / dotnet list --vulnerable, which query the internet)",
    // -- erros do servidor (mensagem; o código HTTP e o request_id não mudam) --------------------------------
    "JSON inválido": "invalid JSON", "cabeçalho X-Maestro-Request ausente": "missing X-Maestro-Request header",
    "cadastro desativado neste servidor": "sign-up is disabled on this server", "corpo grande demais": "request body too large",
    "e-mail ou senha incorretos": "incorrect email or password", "erro interno": "internal error", "faça login": "please sign in",
    "muitas requisições; aguarde um minuto": "too many requests; wait a minute", "não encontrado": "not found",
    "origem não permitida": "origin not allowed", "requisição não suportada": "unsupported request",
    "use Content-Type: application/json": "use Content-Type: application/json", "e-mail inválido": "invalid email",
    "senha fraca: use mais caracteres diferentes": "weak password: use more distinct characters", "senha incorreta": "incorrect password",
    "senha atual incorreta": "incorrect current password", "senha ou código inválido": "invalid password or code", "código inválido": "invalid code",
    "nova senha: 10 a 200 caracteres": "new password: 10 to 200 characters", "a nova senha deve ser diferente da atual": "the new password must differ from the current one",
    "conexão não encontrada": "connection not found", "projeto não encontrado": "project not found", "execução não encontrada": "run not found",
    "proposta não encontrada": "proposal not found", "registro não encontrado": "record not found", "equipe não encontrada": "team not found",
    "workflow não encontrado": "workflow not found", "plano não encontrado": "plan not found", "credencial não encontrada": "credential not found",
    "provedor desconhecido": "unknown provider", "modelo inválido": "invalid model", "modo inválido": "invalid mode",
    "este modo precisa de pelo menos 2 modelos": "this mode needs at least 2 models", "modo individual usa exatamente 1 modelo": "single mode uses exactly 1 model",
    "tarefa: 1 a 20000 caracteres": "task: 1 to 20000 characters", "servidor ocupado; tente em instantes": "server busy; try again shortly",
    "chave de API ausente ou com tamanho inválido": "API key missing or with invalid length",
    "já existe uma validação em andamento para este projeto (proteção contra execução duplicada)":
      "a validation is already running for this project (protection against duplicate runs)",
    "esta validação não está em andamento": "this validation is not running", "falha interna do motor de validação": "internal validation engine failure",
    "decisão deve ser 'aprovar' ou 'rejeitar'": "decision must be 'aprovar' (approve) or 'rejeitar' (reject)",
    "só propostas AGUARDANDO AUTORIZAÇÃO podem ser aprovadas ou rejeitadas": "only proposals AWAITING AUTHORIZATION can be approved or rejected",
    "pasta local não autorizada: o administrador libera pastas em MAESTRO_MAVE_LOCAL_ROOTS":
      "local folder not allowed: the administrator allows folders in MAESTRO_MAVE_LOCAL_ROOTS",
    "origem do projeto: 'maestro' (este MAESTRO), URL https de repositório ou local:<pasta liberada>":
      "project source: 'maestro' (this MAESTRO), an https repository URL or local:<allowed folder>",
    "orçamento do projeto entre US$ 0 e 20": "project budget between US$ 0 and 20", "limite de arquivos por correção entre 1 e 500": "file limit per fix between 1 and 500",
    "nome do projeto: 1–60 caracteres simples": "project name: 1–60 simple characters", "limite de 30 projetos": "limit of 30 projects",
    "nome da credencial: letras maiúsculas, números e _ (ex.: TRADW_API_KEY)": "credential name: uppercase letters, digits and _ (e.g. TRADW_API_KEY)",
    "valor da credencial vazio ou grande demais": "credential value empty or too large",
    "descreva o que validar (ex.: \"validar tudo\", \"testes e segurança\")": "describe what to validate (e.g. \"validar tudo\", \"testes e segurança\")",
    "memória do projeto cheia: apague itens antigos": "project memory full: delete old items", "texto vazio": "empty text",
    "preço fora do intervalo plausível (US$ por milhão de tokens)": "price outside the plausible range (US$ per million tokens)",
    "requisição inválida": "invalid request", "operação inválida": "invalid operation",
  };

  // padrões com variáveis (português → inglês); $1, $2… = partes capturadas, já traduzidas quando possível
  const EN_PATTERNS = [
    [/^Validação #(\d+) iniciada\. Acompanhe abaixo\.$/, "Validation #$1 started. Follow below."],
    [/^Aprovada: execução #(\d+) iniciada só com os arquivos da proposta\.$/, "Approved: run #$1 started with the proposal's files only."],
    [/^Projeto "(.+)" cadastrado\.$/, "Project \"$1\" registered."],
    [/^Credencial (\S+) guardada cifrada\.$/, "Credential $1 stored encrypted."],
    [/^Remover o projeto "(.+)", suas credenciais e execuções\?$/, "Remove the project \"$1\", its credentials and runs?"],
    [/^Remover a conexão "(.+)"\? A chave cifrada será apagada\.$/, "Remove the connection \"$1\"? The encrypted key will be deleted."],
    [/^Remover a equipe "(.+)"\?$/, "Remove the team \"$1\"?"],
    [/^Remover o projeto "(.+)" e toda a sua memória\?$/, "Remove the project \"$1\" and all its memory?"],
    [/^Remover "(.+)"\?$/, "Remove \"$1\"?"],
    [/^Nova chave para "(.+)" \(a antiga só é substituída se a nova funcionar\):$/, "New key for \"$1\" (the old one is replaced only if the new one works):"],
    [/^Teste de "(.+)": (.*)$/, "Test of \"$1\": $2"],
    [/^Conectado: (.*)$/, "Connected: $1"], [/^Conexão salva: (.*)$/, "Connection saved: $1"],
    [/^Conta Microsoft conectada \(última atualização (.+)\)\.$/, "Microsoft account connected (last updated $1)."],
    [/^(\d+) recurso\(s\) de IA encontrado\(s\)\.$/, "$1 AI resource(s) found."],
    [/^Execução #(\d+): (.*)$/, "Run #$1: $2"], [/^Execução #(\d+)$/, "Run #$1"],
    [/^Relatório #(\d+) — (.+) \(versão (.+)\)$/, "Report #$1 — $2 (version $3)"],
    [/^Objetivo: (.*)$/, "Goal: $1"], [/^gasto US\$ (.*)$/, "spent US$ $1"], [/^conferência independente: (.*)$/, "independent check: $1"],
    [/^versão examinada: (.*)$/, "examined version: $1"], [/^permissões: (.*)$/, "permissions: $1"],
    [/^(\d+) módulos$/, "$1 modules"], [/^(\d+) de teste$/, "$1 test modules"], [/^(\d+) dependências internas$/, "$1 internal dependencies"],
    [/^(\d+) dependências internas \((\d+) dinâmicas\)$/, "$1 internal dependencies ($2 dynamic)"],
    [/^ciclos na carga: (\d+)$/, "load-time cycles: $1"], [/^ciclos: (\d+)$/, "cycles: $1"],
    [/^módulos sem teste que os exercite: (\d+)$/, "modules without tests that exercise them: $1"],
    [/^mais dependidos: (.*)$/, "most depended on: $1"], [/^(\d+) arquivos$/, "$1 files"],
    [/^importações com caminho calculado, não resolvidas: (\d+)$/, "imports with computed paths, unresolved: $1"],
    [/^instalação reproduzível: (.*)$/, "reproducible install: $1"], [/^não verificado: (.*)$/, "not verified: $1"],
    [/^Verificações \(última execução de cada projeto\): (.*)\. Correções: (.*)\.$/, "Checks (latest run of each project): $1. Fixes: $2."],
    [/^Decisão: (\S+)(?: → execução #(\d+))? \((.+)\)$/, (m, d, r, w) => `Decision: ${tr(d)}${r ? ` → run #${r}` : ""} (${w})`],
    [/^Escopo aprovado na execução #(\d+): (\d+) arquivo\(s\); fora do escopo, não tocados: (\d+)$/,
      "Scope approved in run #$1: $2 file(s); outside the scope, untouched: $3"],
    [/^corrigir \(até (\d+) arq\.\)$/, "fix (up to $1 files)"],
    [/^Execução #(\d+) em andamento… \(acompanhe em “Execuções de workflows” abaixo\)$/, "Run #$1 in progress… (follow it under “Workflow runs” below)"],
    [/^Últimas 24 h: US\$ (\S+) · 30 dias: US\$ (\S+)\. (.*)$/, "Last 24 h: US$ $1 · 30 days: US$ $2. $3"],
    [/^(\d+) de (\d+)$/, "$1 of $2"], [/^Plano #(\d+) — ordem: $/, "Plan #$1 — order: "],
    [/^estado:? (\S+)$/, (m, s) => `status: ${tr(s)}`], [/^custo (.*)$/, "cost $1"], [/^tokens (.*)$/, "tokens $1"],
    [/^Tempo: (\S+) · custo conhecido: US\$ (.*)$/, "Time: $1 · known cost: US$ $2"],
    [/^Custo conhecido: US\$ (\S+) · chamadas sem custo calculável: (\d+)\. (.*)$/, "Known cost: US$ $1 · calls without computable cost: $2. $3"],
    [/^Roteamento automático \((.+)\)$/, "Automatic routing ($1)"], [/^papel de (.+)$/, "role of $1"],
    [/^⚠ \[(\S+)\] (.*)$/, (m, l, t) => `⚠ [${tr(l)}] ${tr(t)}`], [/^⚠ (.+)$/, (m, t) => `⚠ ${tr(t)}`],
    [/^#(\d+) (.+)$/, (m, n, s) => `#${n} ${tr(s)}`],
    [/^(APROVADO COM EVIDÊNCIA REAL|APROVADO EM SIMULAÇÃO|APROVADO EM TESTE LOCAL|REPROVADO|INCOMPLETO|AGUARDANDO CREDENCIAL|AGUARDANDO AUTORIZAÇÃO|BLOQUEADO POR DEPENDÊNCIA EXTERNA|NÃO TESTADO|APROVADA|PARCIALMENTE VALIDADA|REPROVADA|REVERTIDA|INCONCLUSIVA|NÃO EXECUTADA|EM VERIFICAÇÃO): (\d+)$/,
      (m, st, n) => `${tr(st)}: ${n}`],
    [/^(\d+) aprovados, (\d+) falhas \(código (-?\d+)\)$/, "$1 passed, $2 failed (exit code $3)"],
    [/^(\d+) arquivo\(s\) \.env versionado\(s\)$/, "$1 .env file(s) committed"],
    [/^(\d+) declarada\(s\), todas disponíveis$/, "$1 declared, all available"], [/^ausentes: (.*)$/, "missing: $1"],
    [/^(\d+) apontamentos$/, "$1 findings"], [/^(\d+) vulnerabilidade\(s\) conhecida\(s\)$/, "$1 known vulnerability(ies)"],
    [/^(.*) — correção proposta, não aplicada: (.*)$/, (m, a, b) => `${tr(a)} — fix proposed, not applied: ${tr(b)}`],
    [/^(.*); alteração revertida$/, (m, a) => `${tr(a)}; change rolled back`],
    [/^correção ampla: (\d+) arquivos \(limite do projeto: (\d+)\); não aplicada — aprove ou rejeite a proposta no relatório \(a aprovação vale só para estes arquivos\)$/,
      "broad fix: $1 files (project limit: $2); not applied — approve or reject the proposal in the report (approval covers these files only)"],
    [/^apontamentos reduzidos \((\d+) → (\d+)\); regressão aprovada$/, "findings reduced ($1 → $2); regression tests passed"],
    [/^código de saída (-?\d+)$/, "exit code $1"], [/^duração da suíte: (.+)s$/, "suite duration: $1s"],
    [/^requer orçamento de pelo menos US\$ (\S+) no projeto$/, "requires a project budget of at least US$ $1"],
    [/^credenciais ausentes: (.*)$/, "missing credentials: $1"], [/^não foi possível executar: (.*)$/, "could not run: $1"],
    [/^depende de '(.+)', que terminou como (.+)$/, (m, d, st) => `depends on '${d}', which ended as ${tr(st)}`],
    [/^\[verificação interna\] (\S+) · saída sha256 (\S+)$/, (m, a, h) => `[internal check] ${a} · output sha256 ${h}`],
    [/^\[verificação interna\] (.*)$/, (m, a) => `[internal check] ${a}`],
    [/^saída sha256 (\S+)$/, "output sha256 $1"],
    [/^(.+) — (chave .*)$/, (m, a, b) => `${a} — ${tr(b)}`],
    [/^execução #(\d+) falhou: (.*)$/, (m, n, x) => `run #${n} failed: ${tr(x)}`],
    [/^execução #(\d+): relatório reprovado na verificação independente$/, "run #$1: report failed the independent check"],
    [/^(.+): (.+) reprovado$/, (m, p, t) => `${p}: ${tr(t)} failed`],
    [/^conexão (.+) \((.+)\): (.+)$/, (m, p, l, st) => `connection ${p} (${l}): ${tr(st)}`],
    [/^(\d+) chave\(s\) não decifram com a chave mestra atual$/, "$1 key(s) cannot be decrypted with the current master key"],
    [/^(\d+) chamada\(s\) com falha nas últimas 24 h \(veja Histórico\)$/, "$1 failed call(s) in the last 24 h (see History)"],
    [/^(.+): (APROVADO COM EVIDÊNCIA REAL|APROVADO EM SIMULAÇÃO|APROVADO EM TESTE LOCAL|REPROVADO|INCOMPLETO|AGUARDANDO CREDENCIAL|AGUARDANDO AUTORIZAÇÃO|BLOQUEADO POR DEPENDÊNCIA EXTERNA|NÃO TESTADO|APROVADA|PARCIALMENTE VALIDADA|REPROVADA|REVERTIDA|INCONCLUSIVA|NÃO EXECUTADA|EM VERIFICAÇÃO)( — .*)?$/,
      (m, a, st, r) => `${a}: ${tr(st)}${r ? " — " + tr(r.slice(3)) : ""}`],
  ];

  const EN_WHOLE = new Map([
    [/^Verificações \(última execução de cada projeto\): (.*)\. Correções: (.*)\.$/, "Checks (latest run of each project): $1. Fixes: $2."],
    [/^Últimas 24 h: US\$ (\S+) · 30 dias: US\$ (\S+)\. (.*)$/, "Last 24 h: US$ $1 · 30 days: US$ $2. $3"],
    [/^Tempo: (\S+) · custo conhecido: US\$ (.*)$/, "Time: $1 · known cost: US$ $2"],
    [/^Custo conhecido: US\$ (\S+) · chamadas sem custo calculável: (\d+)\. (.*)$/, "Known cost: US$ $1 · calls without computable cost: $2. $3"],
  ]);
  const WHOLE = [...EN_WHOLE.keys()];
  const norm = (s) => s.replace(/\s+/g, " ").trim();
  let lang = "pt-BR";
  // índice normalizado (espaços e quebras de linha não importam na busca); a busca exata vem antes e preserva "\n"
  const ENN = {};
  for (const [k, v] of Object.entries(EN)) ENN[norm(k)] = v;
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

  function tr(s) {
    if (lang === "pt-BR" || typeof s !== "string") return s;
    const key = norm(s);
    if (!key) return s;
    if (has(EN, s)) return EN[s];
    if (has(ENN, key)) return keepSpaces(s, ENN[key]);
    let m = key.match(/^Erro: (.*?)( \(código [^)]+\))?$/);
    if (m) return `Error: ${tr(m[1])}${m[2] ? m[2].replace("código", "code") : ""}`;
    for (const re of WHOLE) {
      if (re.test(key)) return keepSpaces(s, key.replace(re, (...g) => EN_WHOLE.get(re).replace(/\$(\d)/g, (x, i) => tr(g[+i] || ""))));
    }
    if (key.includes(" · ") && !/^\[verificação interna\]/.test(key)) {
      const parts = key.split(" · "), out = parts.map(tr);
      if (out.some((p, i) => p !== parts[i])) return keepSpaces(s, out.join(" · "));
    }
    for (const [re, rep] of EN_PATTERNS) {
      if (!re.test(key)) continue;
      const out = typeof rep === "function" ? key.replace(re, rep)
        : key.replace(re, (...g) => rep.replace(/\$(\d)/g, (x, i) => (g[+i] === undefined ? "" : tr(g[+i]))));
      return keepSpaces(s, out);
    }
    if (key.includes(", ") && !key.includes(" · ")) {
      const parts = key.split(", "), out = parts.map(tr);
      if (out.every((p, i) => p !== parts[i] || /^[\w.@/-]+$/.test(p))) return keepSpaces(s, out.join(", "));
    }
    m = key.match(/^(.+?): (.+)$/);  // "Rótulo: valor" — traduz o rótulo conhecido (e o valor, se for um texto conhecido)
    if (m && has(ENN, m[1] + ":")) return keepSpaces(s, `${ENN[m[1] + ":"]} ${tr(m[2])}`);
    if (m) {
      const a = tr(m[1]), b = tr(m[2]);
      if (a !== m[1] || b !== m[2]) return keepSpaces(s, `${a}: ${b}`);
    }
    return s;
  }
  // preserva espaços nas bordas (texto entre elementos inline: "Em <a>Conexões</a>, escolha…")
  const keepSpaces = (src, out) => (src.match(/^\s*/)[0] + out + src.match(/\s*$/)[0]);

  // -- aplicação ao DOM ---------------------------------------------------------------------------------------
  const ATTRS = ["placeholder", "title", "aria-label"];
  const SKIP = new Set(["SCRIPT", "STYLE", "CODE", "PRE", "TEXTAREA", "KBD", "SAMP"]);
  const SRC = new WeakMap();  // nó de texto → texto original (pt-BR)
  const OUT = new WeakMap();  // nó de texto → último texto escrito por este módulo
  let observer = null;

  function skipped(node) {
    for (let e = node.nodeType === 1 ? node : node.parentElement; e; e = e.parentElement) {
      if (SKIP.has(e.tagName) || e.getAttribute("translate") === "no") return true;
    }
    return false;
  }
  function textNode(n) {
    if (skipped(n)) return;
    if (!SRC.has(n) || (OUT.has(n) && n.data !== OUT.get(n))) SRC.set(n, n.data);  // o app mudou o texto: nova fonte
    const out = tr(SRC.get(n));
    if (n.data !== out) n.data = out;
    OUT.set(n, n.data);
  }
  function element(e) {
    for (let x = e; x; x = x.parentElement) if (x.getAttribute && x.getAttribute("translate") === "no") return;
    for (const a of ATTRS) {
      if (!e.hasAttribute(a)) continue;
      const k = "i18n" + a.replace(/-(.)/g, (x, c) => c.toUpperCase()).replace(/^./, (c) => c.toUpperCase());
      const cur = e.getAttribute(a);
      if (!(k in e.dataset) || (e.dataset[k + "Out"] !== undefined && cur !== e.dataset[k + "Out"])) e.dataset[k] = cur;
      const out = tr(e.dataset[k]);
      if (cur !== out) e.setAttribute(a, out);
      e.dataset[k + "Out"] = out;
    }
  }
  function apply(root) {
    if (!root) return;
    if (root.nodeType === 3) return textNode(root);
    if (root.nodeType !== 1 && root.nodeType !== 9) return;
    if (root.nodeType === 1) element(root);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) (n.nodeType === 3 ? textNode(n) : element(n));
    // valor inicial de <textarea> ainda não editado (ex.: exemplo de tarefa)
    for (const t of (root.querySelectorAll ? root.querySelectorAll("textarea") : [])) {
      if (!("i18nValue" in t.dataset)) t.dataset.i18nValue = t.defaultValue;
      if (t.value === t.dataset.i18nValue || t.value === t.dataset.i18nValueOut) {
        t.value = tr(t.dataset.i18nValue);
        t.dataset.i18nValueOut = t.value;
      }
    }
  }
  function observe() {
    observer = new MutationObserver((muts) => {
      observer.disconnect();
      for (const m of muts) {
        if (m.type === "characterData") textNode(m.target);
        else if (m.type === "attributes") element(m.target);
        else for (const n of m.addedNodes) apply(n);
      }
      start();
    });
    start();
  }
  function start() {
    observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  function setLang(l, persist = true) {
    lang = LANGS[l] ? l : "pt-BR";
    document.documentElement.lang = lang;
    if (persist) { try { localStorage.setItem(KEY, lang); } catch (e) { /* armazenamento indisponível: vale só nesta sessão */ } }
    const sel = document.getElementById("lang");
    if (sel && sel.value !== lang) sel.value = lang;
    if (observer) observer.disconnect();
    apply(document.body);
    document.title = lang === "en" ? "Maestro Platform" : "Maestro Platform";
    if (observer) start();
  }
  function initial() {
    try { const s = localStorage.getItem(KEY); if (LANGS[s]) return s; } catch (e) { /* sem armazenamento */ }
    const nav = (navigator.languages && navigator.languages[0]) || navigator.language || "en";
    return /^pt\b/i.test(nav) ? "pt-BR" : "en";
  }
  // diálogos nativos usados por platform.js
  for (const f of ["confirm", "alert", "prompt"]) {
    const orig = window[f].bind(window);
    window[f] = (msg, ...rest) => orig(tr(String(msg)), ...rest);
  }

  function boot() {
    const bar = document.querySelector("header .bar");
    if (bar && !document.getElementById("lang")) {
      const wrap = document.createElement("label");
      wrap.className = "lang";
      wrap.setAttribute("translate", "no");
      const sel = document.createElement("select");
      sel.id = "lang";
      sel.setAttribute("aria-label", "Idioma / Language");  // nome acessível bilíngue: reconhecível em qualquer idioma
      for (const [v, name] of Object.entries(LANGS)) {
        const o = document.createElement("option");
        o.value = v; o.textContent = name; o.lang = v;
        sel.append(o);
      }
      sel.addEventListener("change", () => setLang(sel.value));
      wrap.append(sel);
      bar.insertBefore(wrap, document.getElementById("who"));
    }
    observe();
    setLang(initial(), false);
  }
  window.MaestroI18n = { t: (s) => tr(s), setLang, get lang() { return lang; }, LANGS, _EN: EN, _PATTERNS: EN_PATTERNS };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
