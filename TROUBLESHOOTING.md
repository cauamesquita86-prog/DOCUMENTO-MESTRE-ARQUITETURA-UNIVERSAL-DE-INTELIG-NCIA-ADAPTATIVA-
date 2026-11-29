# Solução de problemas

Erros da biblioteca e da instalação: [docs/SOLUCAO_DE_PROBLEMAS.md](docs/SOLUCAO_DE_PROBLEMAS.md). Vitrine:

| Sintoma | Causa provável | Solução |
|---|---|---|
| `OSError: [Errno 98] Address already in use` | porta 8000 ocupada | `python -m maestro serve --port 8010` |
| Página abre, botões dão "HTTP 403" | página servida por outra origem/proxy que remove cabeçalhos | acesse direto `http://127.0.0.1:8000/` |
| "servidor ocupado" (503) | 2 cenários já em execução | aguarde alguns segundos |
| "muitas requisições" (429) | limite por cliente | aguarde 1 minuto |
| Cenários lentos no Windows/macOS | `spawn` inicia um interpretador novo por processo | esperado; ~0,1–0,5 s por processo |
| `FileNotFoundError ... <stdin>` ao usar isolamento | script lido da entrada padrão com `spawn` | salve o código em arquivo e use `if __name__ == "__main__":` |
| `doctor` diz limites "indisponíveis" | Windows | esperado; `memory_limit_mb`/`cpu_seconds` são ignorados |

## Plataforma (`maestro-platform` / `python -m maestro platform`)

| Sintoma | Causa | Solução |
|---|---|---|
| "Não foi possível usar a porta 8100" | outro programa (ou outro MAESTRO) usa a porta | feche-o ou `--port 8101` |
| "chave mestra ausente … o banco já tem chaves de API cifradas" | `master.key` apagada/movida | restaure-a do backup; se perdida de vez: `python -m maestro platform-admin forget-credentials` e cadastre as chaves de novo |
| Histórico com "interrompida (processo encerrado)" | o MAESTRO foi fechado durante uma execução | refaça a execução; workflows aparecem como "interrompida" e têm botão **Retomar** |
| "orçamento … excedido (inclui execuções em andamento)" | a soma das execuções em curso estourou o limite | aguarde terminarem ou ajuste os limites em Consumo |
| "nome de host não permitido (DNS rebinding)" | acessou por um nome que não é `localhost`/`127.0.0.1` | use `http://127.0.0.1:8100/` ou inicie com `--allowed-host seu-nome` |
| "credencial recusada" | chave inválida/revogada | veja [docs/VALIDACAO_REAL.md](docs/VALIDACAO_REAL.md) §5 |
| Esqueci a senha | — | `python -m maestro platform-admin reset-password --email voce@exemplo.com` |
