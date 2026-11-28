# Implantação

> **Decisão do proprietário (2026-11-28): o Maestro não será hospedado.** O GitHub é o ponto de acesso ao projeto, e a demonstração roda apenas localmente (`scripts/serve_site.py`).
>
> O `vercel.json` permanece só como fonte dos cabeçalhos de segurança que o servidor local aplica. Nenhum deploy foi feito.
>
> O conteúdo abaixo documenta a arquitetura da demonstração caso a decisão mude.

## Arquitetura de produção

Site **estático** (`public/`, gerado por `scripts/build_site.py`). O código Python do Maestro roda **no navegador do visitante**, via Pyodide 0.26.4 (Python 3.12 em WebAssembly), carregado do CDN oficial `cdn.jsdelivr.net/pyodide`.

Por que essa arquitetura:

* A demonstração executa o mesmo código testado pelo `pytest`. Os arquivos `.py` publicados são verificados no navegador por SHA-256 contra `data/build.json`.
* Nenhuma operação do visitante roda em servidor. Não há injeção de comandos no servidor, abuso de CPU compartilhada, banco de dados de servidor nem segredos a expor.
* A "memória SQLite" da demonstração existe só na aba do visitante e some ao recarregar a página.

## Componentes

| Item | Configuração |
|---|---|
| Hospedagem | Vercel (site estático), `vercel.json` na raiz: `outputDirectory: public`, sem etapa de build |
| HTTPS | Automático na Vercel, com HSTS |
| Cabeçalhos | CSP restrita (`script-src 'self' cdn.jsdelivr.net 'wasm-unsafe-eval'`, `frame-ancestors 'none'`…), `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP |
| Variáveis de ambiente | Nenhuma (o site não usa segredos) |
| Banco de dados | Nenhum no servidor |
| CI | `.github/workflows/ci.yml`: testes em 3 versões do Python, benchmark de fumaça, `build_site.py --check`, auditoria de dependências |
| Monitoramento | Não configurado. Ver "pendências" |

## Reprodução local idêntica à produção

```bash
python scripts/build_site.py
python scripts/serve_site.py --port 8000     # aplica os mesmos cabeçalhos do vercel.json
```

## Pendências e alternativas

* **Monitoramento:** sem servidor, só faria sentido monitorar a disponibilidade (uptime) e os erros de JavaScript. Fica pendente de decisão do responsável, porque envolve contas de terceiros.
* **Domínio próprio:** pendente; precisa de um domínio registrado pelo responsável.
* **Alternativas de hospedagem:** qualquer hospedagem estática serve (GitHub Pages, Cloudflare Pages, Netlify), desde que os cabeçalhos do `vercel.json` sejam replicados.
* **Dependência do CDN:** se o jsDelivr ficar indisponível, o Laboratório não carrega; as outras páginas funcionam. Alternativa: hospedar o Pyodide junto do site (~14 MB).
