# Visão geral

## Problema

Equipes já usam mais de um provedor de IA (OpenAI, Anthropic, Google, DeepSeek, xAI). Na prática:

* comparam respostas copiando e colando entre abas;
* não sabem quanto cada tarefa custou nem qual modelo vale o preço para cada tipo de trabalho;
* dependem de um único provedor — se ele cai ou muda preço, o trabalho para;
* não querem entregar chaves e dados a mais um serviço hospedado de terceiros.

## O que o MAESTRO faz

Software **instalado localmente** (Windows, macOS, Linux) que conecta as **chaves da própria empresa** (BYOK) e
coordena vários modelos na mesma tarefa: individual, paralelo com comparação, revisão cruzada, consolidação com
divergências explícitas, sequencial, equipes salvas, roteamento automático explicável, planos, workflows com aprovação
humana, memória por projeto e controle de orçamento.

## Diferenciais técnicos (verificáveis no código e nos testes)

1. **Local e BYOK:** nenhum servidor do fornecedor no caminho; chaves cifradas no disco (Fernet), nunca voltam ao navegador.
2. **Honestidade de custos:** o custo é tokens informados pelo provedor × preço que **você** cadastrou; sem preço, o
   custo aparece como *desconhecido* — nunca como zero inventado. Limites por execução/dia/mês com reserva atômica.
3. **Roteamento explicável:** cada escolha mostra a pontuação e **de onde veio cada dado** (observado, avaliado por
   você, declarado pelo provedor, desconhecido). Nenhuma "reputação de marca" entra na conta.
4. **Divergência como informação:** a comparação automática (sem IA) aponta números e trechos que só um modelo deu; a
   consolidação é instruída a preservar divergências.
5. **Resiliência:** falha de um provedor não derruba os demais; streaming com cancelamento real (fecha a conexão).
6. **Workflows retomáveis:** estado persistido por etapa; sobrevive a reinício; aprovação humana com proteção contra
   decisão dupla.
7. **Engenharia verificável:** ~900 testes automatizados, testes de mutação nos controles críticos, CI em 3 sistemas,
   CodeQL, varredura de segredos.

## Casos de uso pretendidos (não validados com clientes)

* Revisão de código ou de documentos com dois modelos e consolidação das divergências.
* Escolha de modelo por custo/qualidade para tarefas recorrentes, com dados da própria empresa.
* Continuidade: tarefa segue com outro provedor quando um falha.
* Fluxos com rascunho → revisão → aprovação humana.

## Limitações conhecidas

* **Nenhuma chamada real a provedor foi concluída e validada ainda.** Tudo foi testado contra simulador de protocolo.
* Windows e macOS validados só em CI (máquinas virtuais), não em máquinas físicas.
* Sem licença escolhida: hoje, juridicamente, "todos os direitos reservados".
* Uso por uma pessoa ou equipe pequena numa máquina; não é um serviço multiempresa nem tem SSO/LDAP.
* Benchmarks de valor são **simulados**; em um deles o roteamento automático ficou abaixo do melhor modelo fixo.
* Entrada só de texto (sem arquivos, imagens ou ferramentas dos modelos).

## Requisitos de uso

Python 3.10+, ~200 MB de disco, navegador moderno, chaves de API dos provedores desejados (assinatura de chat não serve),
saída de rede HTTPS para os provedores.
