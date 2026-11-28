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
| `RuntimeError: An attempt has been made to start a new process before the current process has finished its bootstrapping` (Windows/macOS) | `IsolatedSpecialist` criado fora do bloco principal (modo spawn) | coloque o código em `if __name__ == "__main__":` |
| `ProtocolError: ... não serializável em JSON` | tarefa ou resultado de especialista isolado não é JSON | use tipos JSON (números, texto, listas, dicionários) |
| `WorkerUnavailable: reinícios esgotados` | o especialista isolado morreu mais de `max_restarts` vezes em `restart_window` | corrija o especialista e chame `reset()` |
| `CorruptDatabase: ... restaure de um backup` | arquivo SQLite danificado ou não é um banco | restaure a cópia feita com `ExperienceStore.backup()`; o arquivo danificado não é alterado |
| Ver o que o núcleo está fazendo | logs desativados por padrão | `from maestro.observability import configure_logging; configure_logging("INFO")` |
