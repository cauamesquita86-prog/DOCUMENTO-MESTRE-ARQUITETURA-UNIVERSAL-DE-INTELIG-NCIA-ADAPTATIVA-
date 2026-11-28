# Política de segurança

## Versões suportadas

| Versão | Suporte |
|---|---|
| 0.2.x | ✅ (prova de conceito — não usar em produção) |
| 0.1.x | ❌ |

## Relatando vulnerabilidades

Não abra issue pública para vulnerabilidades. Use o recurso
**Security → Report a vulnerability** (GitHub Private Vulnerability Reporting)
deste repositório. Resposta inicial esperada em até 7 dias.

## Modelo de ameaça atual

Especialistas são código executado **no mesmo processo** do núcleo, com as
mesmas permissões. Portanto:

* **Só registre especialistas de origem confiável.** Não há sandbox.
* Exceções são isoladas, e um timeout devolve o controle ao núcleo. Mas a thread
  do especialista **não é interrompida**: laços infinitos e consumo excessivo de memória
  continuam possíveis (não há isolamento de processo).
* O orçamento (`budget`) limita custo declarado/observado, não recursos do sistema.
* O banco SQLite e o log de auditoria guardam payloads e scores em texto;
  não grave dados sensíveis sem proteger esses arquivos.
* Os solucionadores simulados avaliam expressões via AST com lista branca,
  nunca com `eval`.

## Site público

* Totalmente estático. O código do visitante roda na aba dele, via WebAssembly, e não há execução em servidor.
* CSP restrita, `nosniff`, `frame-ancestors 'none'`, HSTS e `Permissions-Policy` (ver `vercel.json`).
* Os arquivos Python publicados são verificados por SHA-256 no navegador antes de executar.
* Todas as entradas da API de demonstração (`maestro.demo`) são validadas e limitadas; a função de entrada aceita só nomes da lista branca.
* Testado em `tests/test_demo.py` (entradas maliciosas) e `tests/e2e/test_site.py` (navegador real).

## Controles implementados na v0.2

Timeout por especialista, circuit breaker, orçamento, limites de entrada, credenciais lidas só de variáveis de ambiente e nunca registradas, carregamento de snapshot validado, cadeia de hash contra adulteração da memória.

Controles planejados (ROADMAP): execução
em subprocesso, permissões por especialista e interrupção externa.
