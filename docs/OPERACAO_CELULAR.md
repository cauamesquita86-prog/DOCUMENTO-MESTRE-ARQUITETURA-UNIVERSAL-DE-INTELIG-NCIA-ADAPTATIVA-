# Operar o MAESTRO só com o celular

Nada aqui exige computador, terminal Android ou instalação local. Três peças, todas acessadas pelo navegador do
celular (ou pelo app do GitHub):

| Para… | Use | Custo |
|---|---|---|
| **Usar a interface** do MAESTRO (conectar IAs, executar, comparar, custos, histórico, workflows, painel **Operação**) | **GitHub Codespaces** — servidor na nuvem com o MAESTRO já iniciado | cota gratuita mensal da conta GitHub pessoal (ver GitHub → Settings → Billing); depois, cobrança por hora |
| **Rodar testes, cenários, demonstração e benchmark simulado** | **GitHub Actions** → *Nuvem — testes e demonstração* | gratuito em repositório público |
| **Validar provedores reais e benchmark real** | **GitHub Actions** → *Nuvem — provedores reais*, com as chaves em **Secrets** | Actions gratuito; as chamadas às IAs são cobradas pelos provedores, sempre com teto |
| **Pedir mudanças de código** | issue **Tarefa MAESTRO** + sessão do **Claude Code** em claude.ai/code | conforme seu plano |

## 1. Abrir a interface (Codespaces)

1. No celular, abra: **https://codespaces.new/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-?quickstart=1**
   (ou no repositório: **Code → Codespaces → Create codespace on main**). Escolha a máquina de 2 núcleos.
2. Espere a primeira preparação (alguns minutos, só na primeira vez). O MAESTRO **inicia sozinho**.
3. Abra a aba **Ports** (Portas) do editor e toque no endereço da porta **8100 (MAESTRO)**. Ele tem o formato
   `https://<nome-do-codespace>-8100.app.github.dev/`. Guarde esse endereço nos favoritos.
4. A porta é **privada**: só abre logado na **sua** conta GitHub. Não a torne pública. Depois, crie sua conta do
   MAESTRO e ative o 2FA em *Conta e segurança*.
5. Os dados ficam em `/workspaces/.maestro-platform` e **sobrevivem** quando o Codespace para por inatividade.
   Para voltar: github.com/codespaces → seu Codespace → abrir; o MAESTRO reinicia sozinho.
6. Sem chaves ainda? Para conhecer a interface com o simulador: no terminal do Codespace,
   `MAESTRO_SIMULATOR=1 bash scripts/cloud/codespace_start.sh` (pare antes o servidor atual com `pkill -f "maestro platform"`).

**Atenção a custos:** o Codespace consome a cota enquanto **ligado**. Ele para sozinho após o tempo de inatividade
(padrão 30 min; ajuste em github.com/settings/codespaces). **Apagar** o Codespace apaga os dados — faça antes
*Conta → Exportar meus dados*.

## 2. Testes e demonstração na nuvem (Actions)

https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/nuvem-testes.yml → **Run workflow** → escolha:

| conjunto | o que faz | tempo aprox. |
|---|---|---|
| rapido | testes da plataforma, segurança e novidades | 2–3 min |
| completo | suíte inteira (~900 testes) | 5–8 min |
| cenarios-provedores | 5 adaptadores × 10 verificações + cenários A–G (SIMULADOR) | 1–2 min |
| demonstracao | demonstração empresarial em 10 atos (SIMULADOR) | 1 min |
| benchmark-simulado | benchmark dos modos (mundo sintético) | 1 min |
| ciclo-de-vida | iniciar → usar → encerrar → reiniciar → persistência | 1 min |

O resultado aparece na página da execução (**Summary**). Se informar o número de uma issue, ele é comentado lá.

## 3. Provedores reais (Actions + Secrets)

1. **Chaves (uma vez):** https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/settings/secrets/actions → **New repository secret** → nome exato:
   `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY` ou `XAI_API_KEY` → cole a chave de
   **API** (não é a assinatura do ChatGPT/Claude/Gemini). Defina antes um **limite de gasto** no console do provedor.
   Os secrets não aparecem para ninguém, nem para você depois de salvos; para trocar, salve de novo.
2. **Ver os modelos (gratuito):** https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/nuvem-provedores.yml → Run workflow → `verificar-chaves`.
   O resumo lista os modelos de cada provedor.
3. **Preços:** edite pelo celular https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/edit/main/cloud/precos.json e adicione, por exemplo,
   `"openai/gpt-4o-mini": {"entrada": 0.15, "saida": 0.60}` com os valores **da página de preços do provedor**.
4. **Validar:** Run workflow → `validar`, `modelos` = `openai=MODELO anthropic=MODELO`, `max_usd` = `0.05`.
5. **Benchmark:** primeiro `benchmark-simulacao` (não chama nada, mostra quantas chamadas), depois `benchmark` com
   `max_usd` (teto total, máximo 2) e `confirmar` = `SIM`. O relatório fica no Summary e como artefato.
6. **Revogar:** apague o secret e revogue a chave no console do provedor.

## 3b. Microsoft Azure pelo celular

Na interface: **Conexões → Conectar Microsoft Azure → Entrar com a Microsoft** (após a configuração única do
[AZURE_INTEGRATION.md](AZURE_INTEGRATION.md) §Forma 1), ou escolha "Microsoft Azure OpenAI/AI Foundry" no formulário e
cole o ponto de extremidade + chave do Portal Azure. No Actions: Variables `AZURE_OPENAI_ENDPOINT` +
secret `AZURE_OPENAI_API_KEY` (ou OIDC sem segredo) e `modelos = azure-openai=<sua-implantação>`.

## 4. Pedir mudanças de código sem computador

Veja [PROTOCOLO_TAREFAS.md](PROTOCOLO_TAREFAS.md): issue "Tarefa MAESTRO" → sessão do Claude Code em claude.ai/code
→ PR → CI → merge pelo app do GitHub.

## 5. Recuperação

| Situação | O que fazer pelo celular |
|---|---|
| Interface não abre | github.com/codespaces → abra o Codespace (ele reinicia o MAESTRO). Persistindo: terminal do Codespace → `bash scripts/cloud/codespace_start.sh` (mostra o erro) |
| Ver erros do servidor | terminal do Codespace → `tail -n 50 /workspaces/.maestro-platform/servidor.log` |
| Banco suspeito | terminal → `python -m maestro platform-admin check --data /workspaces/.maestro-platform` |
| Backup | terminal → `python -m maestro platform-admin backup --data /workspaces/.maestro-platform --dest /workspaces/backup.sqlite3`; baixe pelo explorador de arquivos do editor (guarde também `master.key` em local separado) |
| Chave mestra perdida | `platform-admin forget-credentials` e recadastre as chaves |
| Codespace apagado | crie outro (passo 1) e restaure o backup com `platform-admin restore` |
| Workflow falhou | abra a execução → job → passo vermelho; ou rode `rapido` para checar o código |
