# Validação em máquinas reais — Windows e macOS

**Estado:** Linux validado em instalação limpa. Windows e macOS: **validados apenas na CI do GitHub** (máquinas
virtuais `windows-latest` e `macos-latest`), que executa: instalação limpa do pacote, os scripts de partida em modo
verificação, o atalho `.command` (macOS), o teste de fumaça do ciclo de vida
([`scripts/smoke_platform.py`](../scripts/smoke_platform.py): iniciar → conta → 2 provedores simulados → execução
paralela → encerrar → reiniciar → persistência → porta ocupada) e a suíte de testes. **Isso não substitui** um teste
numa máquina física com usuário comum (antivírus, SmartScreen/Gatekeeper, Python da Microsoft Store, pastas no OneDrive,
proxy corporativo). Use o roteiro abaixo e registre o resultado em uma issue "Avaliação da plataforma".

## Roteiro (≈ 20 min por sistema)

| # | Passo | Windows | macOS | Esperado |
|---|---|---|---|---|
| 1 | Python | instalar de python.org, marcar *Add to PATH* | python.org ou Homebrew | `python --version` / `python3 --version` ≥ 3.10 |
| 2 | Baixar | Download ZIP → Extrair tudo (não rode de dentro do ZIP) | idem | pasta do projeto |
| 3 | Iniciar | duplo clique em `scripts\start\maestro.bat` | duplo clique em `scripts/start/maestro.command` (1ª vez: botão direito → Abrir) | instala, mostra "Ambiente pronto.", abre o navegador |
| 4 | Bloqueios do sistema | SmartScreen: "Mais informações → Executar assim mesmo"; firewall: **não** é preciso liberar rede (só 127.0.0.1) | Gatekeeper pode pedir confirmação | anote a mensagem exata se aparecer |
| 5 | Simulador | fechar (Ctrl+C) e rodar `scripts\start\maestro.bat --simulator` | `sh scripts/start/maestro.sh --simulator` | faixa "Simulador local ativo" |
| 6 | Uso | criar conta, conectar 2 provedores simulados, executar Paralelo | idem | respostas rotuladas SIMULADO |
| 7 | Encerrar | Ctrl+C (responder "S" se o cmd perguntar) | Ctrl+C | "MAESTRO encerrado." |
| 8 | Persistência | iniciar de novo e entrar | idem | conta, conexões e histórico presentes |
| 9 | Pasta de dados | `%USERPROFILE%\.maestro-platform` | `~/.maestro-platform` | `master.key` e `platform.sqlite3` |
| 10 | Permissões | Propriedades → Segurança: só seu usuário (ver nota) | `ls -l ~/.maestro-platform` → `-rw-------` | — |
| 11 | Fumaça automatizada | `.venv\Scripts\python scripts\smoke_platform.py` | `.venv/bin/python scripts/smoke_platform.py` | "FUMAÇA OK" |
| 12 | Diagnóstico | `.venv\Scripts\python -m maestro platform-admin report` | `.venv/bin/python -m maestro platform-admin report` | JSON sem segredos |

## Diferenças conhecidas por sistema

* **Windows — permissões:** o MAESTRO cria `master.key` com modo 0600, mas no Windows isso não restringe a ACL da
  forma que restringe no Unix; a proteção efetiva é a da sua pasta de usuário. Em máquina compartilhada, use conta de
  usuário separada ou `MAESTRO_MASTER_KEY` vinda de um cofre do sistema.
* **Windows — OneDrive:** se `C:\Users\<você>` estiver sincronizado, prefira `--data` numa pasta local não sincronizada
  (o SQLite em WAL não deve ser sincronizado enquanto o programa roda).
* **Windows — Python da Microsoft Store:** funciona, mas os caminhos ficam virtualizados; o instalador de python.org é o
  recomendado.
* **macOS — `.command` baixado:** o Gatekeeper marca scripts baixados; a 1ª abertura precisa de botão direito → Abrir.
* **Encerramento:** Ctrl+C é o caminho suportado nos três sistemas. Fechar a janela também encerra; os dados já
  gravados ficam íntegros (SQLite com WAL) e execuções em andamento são marcadas como interrompidas na próxima abertura.

## Critério para declarar "validado em máquina real"

Roteiro completo (passos 1–12) sem erro em pelo menos **uma máquina física** de cada sistema, com o relato publicado
(issue) incluindo versão do sistema, do Python e o commit. Até lá, a classificação é **IMPLEMENTADO, MAS NÃO VALIDADO**.
