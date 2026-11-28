# Política de segurança

## Versões suportadas

| Versão | Suporte |
|---|---|
| 0.1.x | ✅ (prova de conceito — não usar em produção) |

## Relatando vulnerabilidades

Não abra issue pública para vulnerabilidades. Use o recurso
**Security → Report a vulnerability** (GitHub Private Vulnerability Reporting)
deste repositório. Resposta inicial esperada em até 7 dias.

## Modelo de ameaça atual

Especialistas são código executado **no mesmo processo** do núcleo, com as
mesmas permissões. Portanto:

* **Só registre especialistas de origem confiável.** Não há sandbox.
* Exceções são isoladas; travamentos, laços infinitos e consumo excessivo de
  memória **não** são (não há timeout nem isolamento de processo).
* O orçamento (`budget`) limita custo declarado/observado, não recursos do sistema.
* O banco SQLite e o log de auditoria guardam payloads e scores em texto;
  não grave dados sensíveis sem proteger esses arquivos.
* Os solucionadores simulados avaliam expressões via AST com lista branca,
  nunca com `eval`.

Controles planejados (ROADMAP, Fase 2/5): timeout por especialista, execução
em subprocesso, permissões por especialista e interrupção externa.
