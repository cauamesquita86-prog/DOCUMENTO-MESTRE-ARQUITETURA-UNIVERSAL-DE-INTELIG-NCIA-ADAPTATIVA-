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
