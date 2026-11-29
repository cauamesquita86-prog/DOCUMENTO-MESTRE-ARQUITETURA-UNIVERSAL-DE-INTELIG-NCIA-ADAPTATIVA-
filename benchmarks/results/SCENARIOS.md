# Auditoria dos provedores e cenários multimodelo — SIMULADO

> **Tudo abaixo roda contra o SIMULADOR LOCAL** (`maestro.platform.simulator`). O protocolo HTTP, a autenticação,
> o SSE, os códigos de erro e o registro de custo são os de produção; as respostas são sintéticas.
> **Isto não é validação com provedores reais** — para isso, veja `docs/VALIDACAO_REAL.md`.

Reproduzir: `python scripts/multimodel_scenarios.py` · resultado: **57/57 verificações aprovadas**

| grupo | verificação | resultado | evidência |
|---|---|---|---|
| provedor:openai | credencial: conectar e validar autenticação | APROVADO | conectada — 2 modelos acessíveis |
| provedor:openai | armazenamento: chave cifrada, só a dica fica legível | APROVADO | cifrada no banco; dica …0001 |
| provedor:openai | consulta de modelos | APROVADO | ['sim-gpt-a', 'sim-gpt-b'] |
| provedor:openai | execução de uma tarefa | APROVADO | 42 na resposta |
| provedor:openai | streaming (SSE) | APROVADO | 5 pedaços; tokens 3/9 |
| provedor:openai | erro de autenticação (401) reconhecido | APROVADO | AuthError sem eco da chave: 127.0.0.1:33789 recusou a credencial (HTTP 401). {"error": {"message": "invalid api key"}} |
| provedor:openai | limite de taxa (429) reconhecido | APROVADO | RateLimited: 127.0.0.1:33789 limitou as requisições (HTTP 429). {"error": {"message": "rate limited"}} |
| provedor:openai | timeout | APROVADO | ProviderTimeout: sem resposta em 0s |
| provedor:openai | cancelamento durante streaming | APROVADO | interrompido em 0.60s; parcial=True |
| provedor:openai | estimativa e registro de custo | APROVADO | tokens 115/9 × preço cadastrado = US$ 0.00030200 (registrado) |
| provedor:anthropic | credencial: conectar e validar autenticação | APROVADO | conectada — 1 modelo acessível |
| provedor:anthropic | armazenamento: chave cifrada, só a dica fica legível | APROVADO | cifrada no banco; dica …0001 |
| provedor:anthropic | consulta de modelos | APROVADO | ['sim-claude-a'] |
| provedor:anthropic | execução de uma tarefa | APROVADO | 42 na resposta |
| provedor:anthropic | streaming (SSE) | APROVADO | 5 pedaços; tokens 3/10 |
| provedor:anthropic | erro de autenticação (401) reconhecido | APROVADO | AuthError sem eco da chave: 127.0.0.1:33789 recusou a credencial (HTTP 401). {"error": {"message": "invalid api key"}} |
| provedor:anthropic | limite de taxa (429) reconhecido | APROVADO | RateLimited: 127.0.0.1:33789 limitou as requisições (HTTP 429). {"error": {"message": "rate limited"}} |
| provedor:anthropic | timeout | APROVADO | ProviderTimeout: sem resposta em 0s |
| provedor:anthropic | cancelamento durante streaming | APROVADO | interrompido em 0.60s; parcial=True |
| provedor:anthropic | estimativa e registro de custo | APROVADO | tokens 125/10 × preço cadastrado = US$ 0.00033000 (registrado) |
| provedor:gemini | credencial: conectar e validar autenticação | APROVADO | conectada — 1 modelo acessível |
| provedor:gemini | armazenamento: chave cifrada, só a dica fica legível | APROVADO | cifrada no banco; dica …0001 |
| provedor:gemini | consulta de modelos | APROVADO | ['sim-gemini-a'] |
| provedor:gemini | execução de uma tarefa | APROVADO | 42 na resposta |
| provedor:gemini | streaming (SSE) | APROVADO | 5 pedaços; tokens 3/10 |
| provedor:gemini | erro de autenticação (401) reconhecido | APROVADO | AuthError sem eco da chave: 127.0.0.1:33789 recusou a credencial (HTTP 401). {"error": {"message": "invalid api key"}} |
| provedor:gemini | limite de taxa (429) reconhecido | APROVADO | RateLimited: 127.0.0.1:33789 limitou as requisições (HTTP 429). {"error": {"message": "rate limited"}} |
| provedor:gemini | timeout | APROVADO | ProviderTimeout: sem resposta em 0s |
| provedor:gemini | cancelamento durante streaming | APROVADO | interrompido em 0.60s; parcial=True |
| provedor:gemini | estimativa e registro de custo | APROVADO | tokens 3/10 × preço cadastrado = US$ 0.00008600 (registrado) |
| provedor:deepseek | credencial: conectar e validar autenticação | APROVADO | conectada — 2 modelos acessíveis |
| provedor:deepseek | armazenamento: chave cifrada, só a dica fica legível | APROVADO | cifrada no banco; dica …0001 |
| provedor:deepseek | consulta de modelos | APROVADO | ['sim-gpt-a', 'sim-gpt-b'] |
| provedor:deepseek | execução de uma tarefa | APROVADO | 42 na resposta |
| provedor:deepseek | streaming (SSE) | APROVADO | 5 pedaços; tokens 3/9 |
| provedor:deepseek | erro de autenticação (401) reconhecido | APROVADO | AuthError sem eco da chave: 127.0.0.1:33789 recusou a credencial (HTTP 401). {"error": {"message": "invalid api key"}} |
| provedor:deepseek | limite de taxa (429) reconhecido | APROVADO | RateLimited: 127.0.0.1:33789 limitou as requisições (HTTP 429). {"error": {"message": "rate limited"}} |
| provedor:deepseek | timeout | APROVADO | ProviderTimeout: sem resposta em 0s |
| provedor:deepseek | cancelamento durante streaming | APROVADO | interrompido em 0.60s; parcial=True |
| provedor:deepseek | estimativa e registro de custo | APROVADO | tokens 115/9 × preço cadastrado = US$ 0.00030200 (registrado) |
| provedor:xai | credencial: conectar e validar autenticação | APROVADO | conectada — 2 modelos acessíveis |
| provedor:xai | armazenamento: chave cifrada, só a dica fica legível | APROVADO | cifrada no banco; dica …0001 |
| provedor:xai | consulta de modelos | APROVADO | ['sim-gpt-a', 'sim-gpt-b'] |
| provedor:xai | execução de uma tarefa | APROVADO | 42 na resposta |
| provedor:xai | streaming (SSE) | APROVADO | 5 pedaços; tokens 3/9 |
| provedor:xai | erro de autenticação (401) reconhecido | APROVADO | AuthError sem eco da chave: 127.0.0.1:33789 recusou a credencial (HTTP 401). {"error": {"message": "invalid api key"}} |
| provedor:xai | limite de taxa (429) reconhecido | APROVADO | RateLimited: 127.0.0.1:33789 limitou as requisições (HTTP 429). {"error": {"message": "rate limited"}} |
| provedor:xai | timeout | APROVADO | ProviderTimeout: sem resposta em 0s |
| provedor:xai | cancelamento durante streaming | APROVADO | interrompido em 0.60s; parcial=True |
| provedor:xai | estimativa e registro de custo | APROVADO | tokens 115/9 × preço cadastrado = US$ 0.00030200 (registrado) |
| cenário | A — execução individual | APROVADO | [sim-claude-a · SIMULADO] Resultado: 395. |
| cenário | B — execução paralela | APROVADO | 3 respostas lado a lado em 0.01s |
| cenário | C — comparação por critérios explícitos (sem nota inventada) | APROVADO | divergência: 2 grupos de respostas distintas; método: similaridade textual (difflib) e conjuntos de números; sem uso de IA |
| cenário | D — consolidação preservando divergências | APROVADO | consolidação preserva a seção de divergências |
| cenário | E — roteamento muda conforme a estratégia (qualidade/custo/latência) | APROVADO | {'quality': 'sim-gemini-a', 'cheapest': 'sim-gemini-a', 'fastest': 'sim-gpt-a', 'balanced': 'sim-gemini-a'} |
| cenário | F — workflow em etapas, persistência e retomada | APROVADO | pausa persistida após reabrir; aprovado → concluída |
| cenário | G — falha de um provedor isolada | APROVADO | {'sim-anthropic·sim-claude-a': 'ok', 'fora-do-ar·sim-gpt-a': 'error'}; execução: concluída (a falha de um provedor não derrubou o outro) |

Limitações: o simulador não mede qualidade de resposta, latência real de rede, preços reais nem
particularidades de cada provedor fora do protocolo (moderação, modelos novos, cotas de conta).
