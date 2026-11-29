# Programa de avaliadores independentes (3 a 5 pessoas)

Objetivo: descobrir, com pessoas que não participaram do desenvolvimento, se o MAESTRO instala, se entende e se é útil.

## Perfil buscado (diversidade de ambiente importa mais que senioridade)

| Vaga | Perfil | Por quê |
|---|---|---|
| 1 | desenvolvedor(a) em **Windows** | validação física do Windows |
| 2 | desenvolvedor(a) em **macOS** | validação física do macOS |
| 3 | pessoa técnica que já paga **2+ provedores** de IA | teste com chaves reais (no limite de gasto dela) |
| 4 | usuário(a) **não desenvolvedor(a)** que usa IA no trabalho | clareza da interface e do guia |
| 5 (opcional) | alguém de empresa que avaliaria compra | visão de piloto e disposição a pagar |

## Convite (texto sugerido)

> Estou buscando 3 a 5 pessoas para avaliar o MAESTRO, um programa local que coordena várias IAs (OpenAI, Anthropic,
> Gemini, DeepSeek, xAI) com as suas próprias chaves. Leva 30–60 minutos. Dá para fazer tudo sem chave nenhuma
> (modo simulador). Não peço chaves, senhas nem dados pessoais; você envia só um relato pelo formulário do GitHub.
> Guia: docs/AVALIACAO_INDEPENDENTE.md

## Regras

* **Nunca** pedir chaves, tokens, senhas, prints da tela de Conexões ou conteúdo de tarefas privadas.
* Avaliador com chave real define limite de gasto no console do provedor **e** no MAESTRO antes de testar; o custo é dele.
* Relatos públicos pelo modelo de issue "Avaliação da plataforma"; vulnerabilidades pelo canal privado ([SECURITY.md](../SECURITY.md)).
* Não editar relatos para parecerem melhores; problemas reportados viram issues.

## Cronograma sugerido

| Semana | Ação |
|---|---|
| 1 | convidar; confirmar sistema operacional de cada um |
| 1–2 | avaliações (roteiro de [AVALIACAO_INDEPENDENTE.md](AVALIACAO_INDEPENDENTE.md)) |
| 3 | consolidar em [RELATORIO_AVALIACOES.md](RELATORIO_AVALIACOES.md); corrigir bloqueadores; responder a cada avaliador |
