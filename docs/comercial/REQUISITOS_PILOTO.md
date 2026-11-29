# Requisitos para pilotos empresariais

## Pré-condições do lado do MAESTRO (hoje NÃO cumpridas)

| Requisito | Estado |
|---|---|
| Licença definida pelo proprietário (e, se aplicável, contrato de licença comercial) | **pendente** |
| Validação com ≥ 2 provedores reais documentada | **pendente** |
| Validação física em Windows e macOS | **pendente** |
| Canal de suporte e de vulnerabilidades definido ([SECURITY.md](../../SECURITY.md)) | existe para vulnerabilidades; suporte comercial não definido |

## Do lado da empresa

| Área | Requisito |
|---|---|
| Máquinas | Windows 10/11, macOS 12+ ou Linux; Python 3.10+; permissão para instalar em pasta do usuário |
| Rede | saída HTTPS para os provedores escolhidos (ex.: `api.openai.com`, `api.anthropic.com`, `generativelanguage.googleapis.com`, `api.deepseek.com`, `api.x.ai`); nenhuma porta de entrada |
| Contas de provedor | chaves de API próprias, com limite de gasto; aceite dos termos de cada provedor sobre dados |
| Dados | definir que dados podem ir a cada provedor; o MAESTRO não anonimiza o conteúdo das tarefas |
| Segurança | revisão do código; política de backup de `master.key`; contas de SO individuais |
| Pessoas | 1 responsável técnico, 2–5 usuários, 4–8 h no total durante 2 semanas |
| Medição | tarefas e critérios definidos antes ([ROTEIRO_AVALIACAO_EMPRESARIAL.md](ROTEIRO_AVALIACAO_EMPRESARIAL.md)) |

## Fora de escopo de um piloto hoje

SSO/LDAP, uso multiempresa num servidor compartilhado, garantias de disponibilidade (SLA), certificações, entrada de arquivos/imagens.
