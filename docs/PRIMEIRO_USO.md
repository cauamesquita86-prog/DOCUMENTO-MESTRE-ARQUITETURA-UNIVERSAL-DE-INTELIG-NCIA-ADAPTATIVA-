# Primeiro uso do MAESTRO (sem conhecer a arquitetura)

**Idioma:** [English](en/FIRST_USE.md) · Português (Brasil)

Tempo estimado: 10 minutos. Tudo roda **no seu computador**; nada é hospedado por terceiros.

## 1. Pré-requisitos

| Sistema | Precisa de |
|---|---|
| Windows 10/11 | Python 3.10+ de python.org (marque **"Add python.exe to PATH"** na instalação) |
| macOS 12+ | Python 3.10+ (python.org ou `brew install python`) |
| Linux | `python3` 3.10+ e `python3-venv` (Debian/Ubuntu: `sudo apt install python3-venv`) |

Internet só é necessária na primeira instalação (dependências) e, depois, para falar com os provedores de IA.

## 2. Baixar

Botão **Code → Download ZIP** no GitHub (e descompacte), ou `git clone <endereço do repositório>`.

## 3. Iniciar

| Sistema | Como |
|---|---|
| Windows | clique duas vezes em `scripts\start\maestro.bat` |
| macOS | clique duas vezes em `scripts/start/maestro.command` (na 1ª vez: botão direito → **Abrir**) |
| Linux | `sh scripts/start/maestro.sh` |

Na primeira vez o script cria um ambiente isolado (`.venv`), instala, roda o diagnóstico (`maestro doctor`) e abre
o navegador em `http://127.0.0.1:8100/`. Nas próximas, só abre.

**Idioma:** na primeira visita a interface segue o idioma do navegador (português para `pt-*`, inglês nos demais).
Troque quando quiser pelo seletor **Idioma / Language** no topo; a escolha fica salva.

**Sem chaves ainda?** Acrescente `--simulator` (ex.: `sh scripts/start/maestro.sh --simulator`). As respostas são
falsas e vêm rotuladas **SIMULADOR/SIMULADO** na tela: servem só para conhecer a interface.

## 4. Conta e primeiro acesso

Crie a conta (e-mail + senha de 10+ caracteres). A conta existe **só nesta máquina**. Opcional: ative 2FA em
*Conta e segurança*.

## 5. Conectar provedores (BYOK — sua própria chave)

Em **Conexões**: escolha o provedor, cole a **chave de API** e clique em **Conectar e testar**. Assinaturas de chat
(ChatGPT Plus, Claude Pro, Gemini Advanced) **não** dão acesso à API. A chave é cifrada no disco e nunca volta ao
navegador; só os 4 últimos caracteres aparecem. Procedimento detalhado e seguro: [VALIDACAO_REAL.md](VALIDACAO_REAL.md).

## 6. Preços (para ver custos)

O MAESTRO **não inventa preços**. Em **Modelos**, cadastre o preço por 1M de tokens do seu contrato. Sem preço, a
execução pede confirmação ("Executar mesmo assim") e o custo aparece como *desconhecido*.

## 7. Executar

No **Orquestrador**: escolha o modo, marque os modelos, escreva a tarefa e clique em **Executar**.

| Modo | Modelos | Para quê |
|---|---|---|
| Individual | 1 | uma resposta |
| Paralelo | 2–6 | mesma tarefa lado a lado + comparação automática (sem IA) |
| Consolidação | 2–6 + consolidador | síntese que lista concordâncias e **divergências** |
| Revisão cruzada | 2–6 | um critica o outro |
| Sequencial | 1–6 | cada etapa recebe a anterior |
| Automático | — | o roteador escolhe pela estratégia (custo, latência, qualidade, confiabilidade) |

As respostas chegam ao vivo; **Cancelar execução** interrompe. Avalie com 👍/👎: isso alimenta o roteador.

## 8. Custos, histórico, workflows, validação

* **Consumo e orçamento:** gasto por modelo e limites por execução/dia/mês (a execução é recusada antes de estourar).
* **Histórico:** todas as execuções; **Abrir** mostra o resultado completo.
* **Workflows:** **Carregar exemplo** → **Salvar** → **Executar**. Etapas com aprovação humana ficam esperando você.
* **Validação Autônoma (MAVE):** cadastre um projeto, diga o que validar e acompanhe o relatório; decida as propostas de
  correção pendentes no painel. Veja [MAVE.md](MAVE.md).

## 9. Encerrar e reiniciar

Feche com **Ctrl+C** na janela do terminal (o programa avisa isso ao iniciar). Contas, chaves cifradas e histórico
ficam em `~/.maestro-platform` (Windows: `C:\Users\<você>\.maestro-platform`). Guarde o arquivo `master.key` junto
com os backups: sem ele as chaves não podem ser decifradas.

## 10. Se algo der errado

`python -m maestro doctor` (diagnóstico) · [TROUBLESHOOTING.md](../TROUBLESHOOTING.md) ·
`python -m maestro platform-admin report` gera um relatório **sem segredos** para pedir ajuda.
