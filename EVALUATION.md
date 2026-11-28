# Protocolo de avaliação externa

Para pesquisadores, desenvolvedores e potenciais parceiros que queiram avaliar o Maestro **sem depender do autor**.
Tempo estimado: 20–40 minutos. Nada exige conta, chave de API ou rede além do `git clone`/`pip`.

## O que você está avaliando

| Parte | Natureza |
|---|---|
| Núcleo (roteamento, timeouts, circuit breaker, isolamento por processo, memória) | **real** |
| Especialistas dos cenários | **determinísticos**, com falhas **injetadas de propósito** |
| Especialistas das tarefas enviadas pela vitrine | **simulados** (erram com probabilidade fixa) + uma ferramenta exata real |
| Modelos de linguagem (LLM) | **nenhum** — adaptadores existem, mas não foram validados com provedores reais |

## Roteiro

| # | Etapa | Comando / ação | O que verificar |
|---|---|---|---|
| 1 | Instalar | [QUICKSTART.md](QUICKSTART.md) | `python -m maestro doctor` termina com "Ambiente pronto." |
| 2 | Entender a arquitetura | [ARCHITECTURE.md](ARCHITECTURE.md) | o fluxo tarefa → coordenador → roteador → processo isolado → memória |
| 3 | Cenários no terminal | `python -m maestro scenario all` | os 7 cenários; tempos medidos; PIDs reais |
| 4 | Vitrine | `python -m maestro serve` → <http://127.0.0.1:8000/> | botões executam; cada resultado explica o que aconteceu |
| 5 | Enviar tarefa | seção "Envie uma tarefa" | análise do roteador, especialista escolhido, resposta esperada vs. obtida |
| 6 | Falhas e recuperação | cenários 3–6 | núcleo continua atendendo; timeout ≈ 0,5 s; circuito abre; processo reinicia |
| 7 | Memória | cenário 7 | adulteração detectada na linha certa; restauração íntegra |
| 8 | Celular | abra a vitrine numa tela estreita (ou DevTools) | sem rolagem horizontal; tudo clicável |
| 9 | Testes | `pip install -e ".[dev]" && pytest -q` | contagem esperada no README §2 |
| 10 | Controles críticos | `python scripts/mutation_check.py` | "14/14 mutações detectadas" |
| 11 | Carga local | `python scripts/load_web.py` | compare com [benchmarks/results/WEB_LOAD.md](benchmarks/results/WEB_LOAD.md) (depende da máquina) |
| 12 | Limitações | README §11, [PUBLIC_DEMO.md](PUBLIC_DEMO.md) | o que ainda não é feito |

## Como relatar

* Problema ou divergência da documentação: issue **"Relatar bug"** (inclua o código de requisição mostrado na interface, se houver).
* Avaliação completa: issue **"Avaliação externa"**.
* Ideia ou melhoria: issue **"Propor funcionalidade"**.
* Vulnerabilidade: **nunca** em issue pública — Security → Report a vulnerability ([SECURITY.md](SECURITY.md)).

## Limites de uma avaliação local

Uma vitrine pública, quando existir, terá limites de requisições e de processos por visitante e **não** permitirá
provocar falhas arbitrárias: só os 7 cenários predefinidos. Testes destrutivos (SIGKILL, carga) são para a sua
própria máquina.
