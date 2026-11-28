# Solução de problemas

| Sintoma | Causa provável | Solução |
|---|---|---|
| `ModuleNotFoundError: No module named 'maestro'` ao rodar `examples/` | pacote não instalado ou venv não ativado | ative o venv e rode `pip install -e ".[dev]"` |
| `error: Multiple top-level packages` ou falha no `pip install -e` | `pip` antigo | `python -m pip install --upgrade pip` |
| `python3: command not found` (Windows) | no Windows o comando é `py` ou `python` | use `py -m venv .venv` |
| PowerShell recusa `Activate.ps1` | política de execução | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `1 skipped` no `pytest` | teste de navegador sem Playwright/Pyodide | esperado; veja [TESTES.md](TESTES.md#navegador--m-e2e--opcional) |
| Teste de desempenho falha numa máquina muito lenta | limites de vazão | rode `pytest -m performance -s` para ver as taxas e abra uma issue com elas |
| `BackendError: variável de ambiente ... não definida` | adaptador de LLM sem chave | veja [CONFIGURACAO.md](CONFIGURACAO.md); para modelo local use `api_key_env=None` |
| `RuntimeError: banco com schema N mais novo` | banco criado por versão mais nova do Maestro | atualize o Maestro; não há downgrade de schema |
| `verify_chain()` retorna `(False, id)` | o banco foi alterado fora do Maestro | restaure de um backup (`ExperienceStore.backup`) |
| A página da demonstração local não carrega o laboratório | sem acesso a `cdn.jsdelivr.net` | o laboratório precisa de internet para baixar o Pyodide |
| Repositório no GitHub mostra só um README curto | o código está na branch `claude/adaptive-intelligence-architecture-u7zuhm` | troque de branch no seletor do GitHub ou rode `git checkout` nela |
