# Integração Microsoft Azure (Azure OpenAI e Azure AI Foundry)

**Estado:** implementada e testada contra simuladores dos protocolos da Microsoft (login, Resource Manager, Azure
OpenAI, Model Inference API). **Ainda não validada com uma conta Azure real.** O resultado real aparece em
`docs/ESTADO_OPERACIONAL_MAESTRO.md` quando houver.

## Arquitetura

O Azure entra no **mesmo adaptador** dos outros provedores (`platform/providers.py`) como duas famílias:

| Provedor no MAESTRO | Serviço | Rota usada | Autenticação | Onde vai a implantação |
|---|---|---|---|---|
| `azure-openai` — Microsoft Azure OpenAI | Azure OpenAI (ou recurso AI Services) | `POST {recurso}/openai/deployments/{implantação}/chat/completions?api-version=2024-10-21` | cabeçalho `api-key` ou token Entra (`Bearer`) | na URL |
| `azure-foundry` — Microsoft Azure AI Foundry | Azure AI Model Inference API (modelos OpenAI e de outros fornecedores implantados no recurso) | `POST {recurso}/models/chat/completions?api-version=2024-05-01-preview` | idem | campo `model` do corpo |

Streaming (SSE), cancelamento, erros tipados (401/403 credencial, 429 limite, 404 implantação inexistente),
custos, orçamento, roteador, paralelo, consolidação, workflows, memória e benchmark funcionam igual aos demais: o núcleo
não distingue o Azure — cada **implantação** é um "modelo" com estatísticas, preço e notas próprios.

A descoberta usa `platform/azure.py` (sem bibliotecas extras): **Microsoft Entra ID** (OAuth 2.0 código de
dispositivo; credenciais de aplicativo com federação OIDC do GitHub) e **Azure Resource Manager** (assinaturas →
contas `OpenAI`/`AIServices` → implantações → `listKeys`).

## Sem IP, sem porta

O único dado de endereço é o **ponto de extremidade do recurso** que o Portal Azure mostra (ou que a descoberta
encontra sozinha). O MAESTRO só aceita `https://<nome>.openai.azure.com`, `https://<nome>.cognitiveservices.azure.com`
e `https://<nome>.services.ai.azure.com` — IP, porta, `http` e qualquer outro domínio são recusados (o que também
impede SSRF). Rotas e versões de API são montadas internamente.

## As duas modalidades (interface → Conexões → Conectar Microsoft Azure)

| | **Conectar automaticamente com Microsoft** | **Configurar conexão manualmente** |
|---|---|---|
| O que você faz | toca em *Entrar com a Microsoft*, digita o código em microsoft.com/devicelogin e autoriza | cola ponto de extremidade, chave e nome da(s) implantação(ões) do Portal Azure |
| O MAESTRO faz | encontra assinaturas, recursos e implantações (só os acessíveis à sua conta), pega a chave do recurso escolhido, testa e conecta; **a cada "Descobrir" atualiza o catálogo** das conexões desse recurso (novas implantações entram, removidas/falhas saem) | valida o domínio, testa a chave, lista as implantações quando o recurso permite e **testa cada implantação informada** com 1 token (descarta as que não existem) |
| Guarda | token de renovação Microsoft (cifrado) + chave do recurso (cifrada) | só a chave do recurso (cifrada) |
| Requisito | aplicativo registrado no Entra ID (configuração única, §Forma 1) | nenhum |
| Desconectar / reconectar | *Desconectar conta Microsoft*; entrar de novo atualiza as permissões | *Remover* / *Trocar chave* na lista de conexões |

Você escolhe livremente; as duas resultam no mesmo tipo de conexão no roteador.

## Três formas de conectar (detalhe técnico)

| Forma | Para quem | O que você informa | Descobre sozinho |
|---|---|---|---|
| **1. Entrar com a Microsoft** (interface → Conexões → *Conectar Microsoft Azure*) | uso diário pelo celular | nada além do login Microsoft | assinaturas, recursos, implantações, chave do recurso |
| **2. Por chave** (formulário de Conexões → "Microsoft Azure …") | sem registrar aplicativo | ponto de extremidade + chave (+ nomes das implantações no Foundry) | implantações (Azure OpenAI, quando o recurso lista) |
| **3. GitHub Actions** (*Nuvem — provedores reais*) | validação e benchmark na nuvem | Variables com o endereço; secret com a chave **ou** identidade federada OIDC (sem segredo) | implantações informadas em `modelos` |

### Forma 1 — configurar uma vez (pelo navegador do celular)

1. portal.azure.com → **Microsoft Entra ID → Registros de aplicativo → Novo registro**: nome "MAESTRO", contas "deste
   diretório" (ou multilocatário) → Registrar. Copie o **ID do aplicativo (cliente)** e o **ID do diretório (locatário)**.
2. No aplicativo: **Autenticação → Permitir fluxos de cliente público = Sim** (necessário para o código de dispositivo).
3. **Permissões de API → Adicionar → Azure Service Management → Delegada → user_impersonation**. O MAESTRO age com as
   **suas** permissões; nada de permissão administrativa global.
4. Seu usuário precisa, no recurso de IA: **Leitor** (ver recursos e implantações) e **Cognitive Services User**
   (permite `listKeys`). Sem `listKeys`, use a Forma 2.
5. No Codespace: github.com/settings/codespaces → **Secrets → New secret** `MAESTRO_AZURE_CLIENT_ID` (e, opcional,
   `MAESTRO_AZURE_TENANT` = ID do locatário), liberado para este repositório. Reinicie o Codespace.
6. Interface → Conexões → **Entrar com a Microsoft** → abra microsoft.com/devicelogin, digite o código, autorize →
   **Descobrir recursos** → **Conectar (Azure OpenAI)** ou **Conectar (AI Foundry)** no recurso desejado.

### Forma 3 — sem segredo permanente no GitHub (OIDC)

No aplicativo do passo 1: **Certificados e segredos → Credenciais federadas → GitHub Actions**: organização
`cauamesquita86-prog`, repositório deste projeto, entidade **Branch = main**. Dê ao aplicativo o papel
**Cognitive Services OpenAI User** no recurso. No GitHub: https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/settings/variables/actions → Variables
`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_OPENAI_ENDPOINT` (ou `AZURE_FOUNDRY_ENDPOINT`). Ou, mais simples:
secret `AZURE_OPENAI_API_KEY` / `AZURE_FOUNDRY_API_KEY`. Depois: Actions → *Nuvem — provedores reais* →
`verificar-chaves` (gratuito) → `validar` com `modelos = azure-openai=<sua-implantação>`.

## Segurança

* Chave e tokens: cifrados no cofre (Fernet, por usuário); nunca vão ao navegador, a logs, a relatórios ou a commits;
  mensagens de erro passam por redação. O token de renovação da Microsoft é rotacionado a cada uso.
* Revogação: **Desconectar conta Microsoft** apaga o token local; para cortar no lado da Microsoft, remova o
  consentimento em myapplications.microsoft.com (ou desative o aplicativo). Chaves: regenere no Portal e use *Trocar chave*.
* Isolamento: vínculos, conexões e auditoria são por usuário (teste de isolamento). Auditoria: `azure.login_start`,
  `azure.linked`, `azure.discover`, `azure.connect`, `azure.unlinked` (painel **Operação**).
* Recurso com `disableLocalAuth` (só Entra ID): a Forma 1 informa e recusa; use a Forma 3 (OIDC) para executar.

## Custos

O MAESTRO **não inventa preços**: cadastre em *Modelos* o preço por 1M tokens da **implantação** (o preço Azure
depende de modelo, região e tipo de implantação — consulte a página de preços do Azure OpenAI/Foundry). Sem preço, o
custo aparece como desconhecido e a execução pede confirmação. Orçamento por execução/dia/mês vale igual. Descobrir
recursos e listar implantações não gera custo de inferência.

## Limitações conhecidas

* Não validado com conta Azure real (falta credencial).
* Modelos de raciocínio (série o) exigem `max_completion_tokens`; para o Azure o MAESTRO ainda envia `max_tokens`
  (só a OpenAI direta recebe `max_completion_tokens`) → essas implantações podem responder erro 400.
* Endpoints serverless por modelo (`*.models.ai.azure.com`, `*.inference.ai.azure.com`) e nuvens soberanas
  (Azure Government/China) ainda não estão na lista de domínios aceitos.
* Na interface, a execução usa a chave do recurso; execução só com Entra ID (sem chave) está disponível no Actions (OIDC).
* Foundry multi-modelo não lista implantações por chave: use a Forma 1 ou informe os nomes.

## Testes

`tests/test_azure.py` (protocolos, domínios aceitos, chave + implantações manuais, consolidação com outros provedores,
roteador, orçamento, isolamento, login por código, descoberta, `listKeys`, renovação, revogação, OIDC),
`tests/test_nuvem.py` (Actions com Azure) e `tests/test_platform_ui.py` (fluxo no navegador de celular).

## Recuperação

| Problema | Ação |
|---|---|
| "acesso expirou ou foi revogado" | Entrar com a Microsoft de novo |
| "não lista implantações" | informe os nomes no campo Implantações, ou use a Forma 1 |
| 404 `DeploymentNotFound` | o nome da implantação mudou: *Descobrir recursos* de novo ou edite a conexão |
| chave regenerada no Portal | *Trocar chave* na conexão |
