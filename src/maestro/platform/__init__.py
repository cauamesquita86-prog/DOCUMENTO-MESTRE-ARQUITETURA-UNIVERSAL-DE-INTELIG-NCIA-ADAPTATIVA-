"""MAESTRO Platform — orquestração multimodelo com provedores reais (BYOK).

Camadas (ver docs/PLATAFORMA.md):

* ``vault``        — criptografia das chaves de API (Fernet; chave mestra fora do banco);
* ``store``        — usuários, sessões, credenciais cifradas, execuções, chamadas, equipes, orçamento (SQLite);
* ``providers``    — adaptadores oficiais: OpenAI, Anthropic, Google Gemini, DeepSeek, xAI;
* ``registry``     — catálogo dinâmico de modelos (o que o provedor informa; o resto é "desconhecido");
* ``orchestrator`` — modos individual, paralelo, sequencial, revisão cruzada e consolidação;
* ``app``          — API HTTP autenticada e interface web (``python -m maestro platform``).

Requer o extra ``platform`` (``pip install -e ".[platform]"``) por causa da criptografia.
"""
