# MAVE — Motor de Validação Autônoma do MAESTRO

Você escolhe um projeto, escreve o que quer validar e o MAVE faz o resto: descobre a arquitetura, planeja, executa,
verifica de forma independente, corrige o que você autorizou, repete os testes e entrega um relatório com evidências.
Interface: **Validação** (celular ou computador). Linha de comando: `python scripts/mave_run.py`.

## Fluxo

1. **Projeto** — origem: `maestro` (o próprio MAESTRO), URL `https://` de repositório (github.com, gitlab.com,
   bitbucket.org; privado → credencial `GIT_TOKEN` do projeto) ou `local:<pasta>` (só pastas liberadas pelo
   administrador em `MAESTRO_MAVE_LOCAL_ROOTS`). Autorizações por projeto: **executar código**, **corrigir**,
   **internet**, **orçamento** (US$ 0–20) para testes pagos.
2. **Objetivo** em linguagem natural ("validar tudo", "testes e segurança", "provedores reais"…) → áreas:
   estrutura, testes, qualidade, segurança, dependências, desempenho, API/web, provedores.
3. **Descoberta** (só leitura): linguagens, frameworks, bancos, testes e executor, rotas, variáveis de ambiente usadas,
   CI, Docker, `maestro-validate.json` (opcional: `start`, `health`, `routes` para testar o serviço).
4. **Plano**: verificações com nível de prova, credenciais/autorizações necessárias, custo estimado e dependências.
5. **Execução isolada**: ambiente limpo (o projeto NÃO enxerga chaves do MAESTRO; só as credenciais associadas a ele),
   limite de tempo por verificação e total, limite de CPU, cancelamento, uma execução por projeto (sem duplicadas).
6. **Verificação independente** (`Verifier`): o estado final é recalculado só a partir da evidência bruta (saída e código
   de saída) — o executor não aprova. Ex.: código 0 com "2 failed" na saída → REPROVADO; tudo ignorado → INCOMPLETO.
7. **Correção autorizada**: ferramenta determinística (ex.: `ruff --fix`), uma tentativa por verificação (sem laço),
   **nunca em arquivos de teste** (revertidos se tocados, inclusive `teste_*.py`/`testes/`), diff com hash registrado,
   **nada enviado ao repositório remoto**. Depois: repete a verificação e roda a **regressão** (suíte de testes).
8. **Relatório**: plano, resultados, evidências (comando, código, início e fim da saída, SHA-256, duração, commit),
   correções, regressões, gasto, pendências e hash do relatório; reconferido por `verify_report` (hash, aprovação sem
   evidência, "real" com nível errado, evidência que não sustenta a aprovação).

## Níveis de prova e estados

Níveis: 1. análise estática · 2. teste local · 3. teste simulado · 4. integração real · 5. validação operacional.
Estados: APROVADO COM EVIDÊNCIA REAL · APROVADO EM SIMULAÇÃO · APROVADO EM TESTE LOCAL · REPROVADO · INCOMPLETO ·
AGUARDANDO CREDENCIAL · AGUARDANDO AUTORIZAÇÃO · BLOQUEADO POR DEPENDÊNCIA EXTERNA · NÃO TESTADO.
Não há nota geral: cada item mostra o próprio estado. Simulação nunca vira "real" (teste automatizado garante).

## Credenciais

Cadastre uma vez em **Validação → Credencial**: cifrada no cofre, nunca exibida, mascarada nas evidências, injetada
só nos projetos a que pertence (ou em todos, se você escolher), com "último uso" e **Revogar**. Testes com provedores
reais do MAESTRO usam as conexões da aba Conexões (inclusive Azure, automática ou manual) e o orçamento do projeto.

## Custos e limites

Orçamento por projeto (padrão US$ 0 = nada pago roda; o teste real aparece como AGUARDANDO AUTORIZAÇÃO). Tempo máximo
por verificação e por execução; CPU limitada; projetos financeiros: só testes locais/simulados — o MAVE não executa
operações de mercado e não envia ordens.

## Evidências desta versão (2026-11-29)

* **Autovalidação do MAESTRO** (`benchmarks/results/MAVE_MAESTRO.md`): 11 verificações aprovadas (estáticas, 932 testes
  locais, interface no navegador, ciclo de vida, 57/57 cenários simulados), provedores reais AGUARDANDO AUTORIZAÇÃO,
  conferência independente ok. Três defeitos do próprio MAVE foram encontrados assim e corrigidos com teste.
* **Projeto externo TRADW** (repositório privado; relatório não publicado aqui): ver ESTADO_OPERACIONAL_MAESTRO.md.

## Limitações

* Interpretação do objetivo por palavras-chave (determinística), não por IA.
* Correção automática só de problemas que uma ferramenta determinística resolve (lint); falhas de lógica são
  diagnosticadas com evidência, não corrigidas automaticamente.
* Serviço web de projeto externo só é testado se declarado em `maestro-validate.json`; integração real de projeto
  externo também precisa ser declarada.
* Dependências do projeto precisam estar instaladas no ambiente (o MAVE ainda não cria ambiente virtual próprio).
* Não envia correções ao repositório (PR) — exigiria token com escrita; fica como diff no relatório.
