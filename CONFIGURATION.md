# Configuração

## Opções de `python -m maestro platform`

| Opção | Padrão | Efeito |
|---|---|---|
| `--host` | `127.0.0.1` | só a sua máquina acessa. Outro valor expõe na rede: use HTTPS na frente e `--secure-cookie` |
| `--port` | `8100` | porta |
| `--data` | `~/.maestro-platform` | banco e chave mestra |
| `--simulator` | desligado | provedores SIMULADOS (sem chave; sem IA real), sempre rotulados na tela |
| `--no-signup` | desligado | impede novos cadastros (útil depois de criar a sua conta) |
| `--secure-cookie` | desligado | cookie só por HTTPS |
| `--allow-custom-base-url` | desligado | permite endereço de API personalizado (risco de SSRF se exposto) |
| `--allowed-host NOME` | só `127.0.0.1`/`localhost` | outro nome de host aceito (proteção contra DNS rebinding); repita para vários |
| `--open` | desligado | abre o navegador ao iniciar |

## Variáveis de ambiente

Veja [.env.example](.env.example): `MAESTRO_MASTER_KEY` (opcional; senão usa `master.key`) e
`MAESTRO_LIVE_<PROVEDOR>_KEY` (só para os testes reais; hífen vira sublinhado, ex.: `MAESTRO_LIVE_AZURE_OPENAI_KEY`). A chave sozinha libera apenas a listagem de modelos (gratuita); a geração (paga) exige também `MAESTRO_LIVE_<PROVEDOR>_MODEL` e `MAESTRO_LIVE_CONFIRM_PAID=1`; Azure exige `MAESTRO_LIVE_<PROVEDOR>_ENDPOINT`. Teto global do operador: `MAESTRO_GLOBAL_DAILY_USD` e `MAESTRO_GLOBAL_MONTHLY_USD` (soma de todos os usuários **deste processo**; com teto ativo, modelos sem preço são recusados; valor inválido bloqueia as execuções). **Chaves de API não vão em variáveis:** cadastre na interface.

## Na interface

* **Conexões:** chaves por provedor; **Modelos:** preço por milhão de tokens (seu contrato) e especialidades/exclusões
  usadas pelo roteador; **Consumo:** limites por execução, dia e mês e confirmação para preço desconhecido;
  **Conta:** senha, 2FA, sair de todos os dispositivos, exportar dados, excluir conta.

Guias: [docs/EQUIPES.md](docs/EQUIPES.md) · [docs/WORKFLOWS.md](docs/WORKFLOWS.md) · [docs/MEMORIA.md](docs/MEMORIA.md) ·
[docs/CUSTOS.md](docs/CUSTOS.md) · [docs/PLATAFORMA.md](docs/PLATAFORMA.md) (arquitetura e API HTTP).
