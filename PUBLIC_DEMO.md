# Vitrine pública: segurança e hospedagem

**Estado: não publicada.** A vitrine roda localmente (`python -m maestro serve`) e em contêiner
(`Dockerfile`). Nenhuma hospedagem foi contratada nem configurada.

## Modelo de segurança (implementado em `src/maestro/server.py`, testado em `tests/test_server.py`)

| Risco | Controle |
|---|---|
| Execução arbitrária | não existe rota que receba código, comando ou arquivo; só 7 cenários por nome (lista branca) e tarefas de 6 categorias com entrada validada (expressões por AST com lista branca, ≤ 400 caracteres; listas ≤ 1000 inteiros) |
| Exposição acidental | escuta em `127.0.0.1` por padrão; `--host` explícito para rede |
| CSRF / outras origens | POST exige `X-Maestro-Request: 1` e `Content-Type: application/json`; `Origin` diferente do host → 403; sem cabeçalhos CORS |
| Abuso / DoS | corpo ≤ 2 KiB; 60 req/min e 8 cenários/min por cliente; no máximo 2 cenários com processos simultâneos (503 acima disso); no máximo 64 conexões simultâneas e 10 s de ociosidade por conexão (contra slowloris); 200 sessões no total e 20 por cliente; leituras não criam sessão; 30 min de inatividade |
| Esgotamento de recursos | cada processo de cenário tem timeout e é encerrado ao fim; o filho se encerra sozinho se o servidor morrer; no contêiner use `--memory`, `--cpus`, `--pids-limit` |
| Vazamento entre visitantes | sessão por cookie aleatório (256 bits), HttpOnly, SameSite=Strict; núcleo, memória e histórico por sessão; cookie desconhecido gera sessão nova vazia |
| Vazamento de dados internos | erros genéricos (sem pilha, caminho ou ambiente); diretório temporário do cenário 7 não aparece na resposta; logs com IP em hash e mascaramento de segredos |
| Clickjacking / injeção no navegador | CSP `default-src 'self'` (sem scripts inline nem externos), `X-Frame-Options: DENY`, `nosniff`; a interface insere dados só com `textContent` |
| Falsificação de IP | `X-Forwarded-For` ignorado, a menos que `--trust-proxy` (use só atrás de proxy confiável) |

Não há interface administrativa. Cada resposta traz `X-Request-Id`; erros mostram o mesmo código ao visitante e nos
logs do servidor, para diagnóstico sem expor detalhes internos.

Limitações conhecidas: limites por IP tratam como um só cliente quem compartilha NAT (escritórios, redes móveis);
o servidor é um único processo (sem alta disponibilidade); `--trust-proxy` só deve ser usado atrás de proxy confiável.

## Onde hospedar (avaliação, sem contratação)

A vitrine precisa de um **processo Python persistente que possa criar subprocessos**. Isso exclui plataformas
de funções efêmeras como opção principal.

| Opção | Subprocessos | Persistente | Custo | Observação |
|---|---|---|---|---|
| Vercel Functions | limitado | não | plano gratuito existe | não adequado ao isolamento por processo; o site estático antigo (Pyodide, `public/`) roda no navegador e **não** demonstra isolamento |
| GitHub Pages | não (só estático) | — | grátis | serve só documentação |
| Contêiner (Render, Fly.io, Railway, Google Cloud Run, Hugging Face Spaces com Docker) | sim | sim (ou por requisição) | há camadas gratuitas com limites que mudam; verifique antes | **recomendado**: usa o `Dockerfile` sem mudanças |
| VPS própria | sim | sim | pago | mais controle, mais manutenção |

### Passos para publicar (dependem do dono do repositório)

1. Escolher o provedor e criar a conta (decisão e credenciais do dono).
2. Apontar o serviço para este repositório e para o `Dockerfile`; porta 8000.
3. Comando: `python -m maestro serve --host 0.0.0.0 --port 8000 --secure-cookie --trust-proxy`
   (as duas últimas opções só atrás do HTTPS do provedor).
4. Limitar recursos do contêiner (sugestão: 1 CPU, 512 MB, 128 processos).
5. Conferir `GET /api/health` e rodar `scripts/load_web.py` contra uma cópia local antes de divulgar.
