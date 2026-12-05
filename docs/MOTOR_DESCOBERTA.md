# Motor de descoberta

Implementação: `src/maestro/discovery/` (engine, store, cli). Testes: `tests/test_discovery.py`.

## O que faz

```
fontes (Source) → coleta → normalização → classificação → deduplicação → relevância → evidência → SQLite
```

```bash
python -m maestro discovery run empresas.json observacoes.csv     # processa e grava
python -m maestro discovery report                                  # achados de fontes LOCAIS
python -m maestro discovery report --include-fixture                # inclui os SIMULADOS
```

Registro esperado (JSON: lista de objetos; CSV: cabeçalho). Obrigatórios: `organization` e `problem`
(também aceitos `empresa`, `problema`). Opcionais: `sector`, `region`, `source_url`, `observed_at`
(`AAAA-MM-DD` ou `DD/MM/AAAA`), `size`.

## Regras

| Etapa | Regra |
|---|---|
| Fontes | Só `local` (arquivos do usuário) e `fixture` (código/testes). Qualquer outra origem é recusada sem ser chamada. Sem rede, sem API paga. Até 10 000 registros e 20 MiB por fonte. |
| Normalização | Remove caracteres de controle, limita campos a 2000 caracteres; chave da organização sem acento, caixa, pontuação e sufixo societário (Ltda, S.A., Inc…). |
| Classificação | Termos fixos em pt-BR e en para custos, atendimento, processos, conformidade e tecnologia. Determinística e auditável. |
| Deduplicação | Mesma organização + mesmas categorias = um achado; cada fonte vira uma evidência (fonte, origem, hash SHA-256 do registro bruto, data de coleta, URL). Uma fonte pode completar campos que outra deixou vazios. |
| Incompletos | Campo faltando vira marca de qualidade (`sem sector`, `data inválida`). Nada é inventado. Sem organização ou sem problema: descartado e contado. |
| Desatualizados | `observed_at` mais velho que `--max-age-days` (365) marca `stale` e reduz a relevância à metade. |
| Relevância | 0–1: peso da categoria, −0,08 por marca de qualidade, ×0,5 se desatualizado, +0,05 por fonte distinta (até +0,15). |
| Persistência | SQLite próprio (`~/.maestro/discovery/discovery.sqlite3` ou `--db`), separado da plataforma. Gravação em transação única; regravar o mesmo relatório não duplica achados nem evidências; um achado confirmado por fonte local nunca volta a ser "fixture". |
| Simulado | Achados só de fixture saem rotulados "SIMULADO — dado de fixture, não é descoberta real" e não aparecem no `report` padrão. |
| Ação externa | Nenhuma. O motor não contata empresas. Contato comercial continua exigindo aprovação humana (MACS). |

## Integração com a plataforma (N-04)

| Caminho | Como |
|---|---|
| Usuário | `POST /api/discovery` `{"records": [...], "label": "..."}` → relatório; `GET /api/discovery` → achados com evidências. `Maestro.discovery_ingest` / `discovery_findings`. |
| Agentes | Só pelo MACS: ferramentas `descoberta.processar` (`write_internal`) e `descoberta.consultar` (`read`), **fora do perfil padrão** (negadas até o proprietário conceder); sujeitas a kill switch, nível e barreira de tempo. O resultado de `consultar` sai marcado `untrusted_data`. |
| Armazenamento | Um SQLite por usuário em `<dados>/discovery/<id>.sqlite3`, apagado com a conta; cada ingestão é auditada (`discovery.ingest`). |
| Contas de demonstração | Sem acesso (lista de rotas permitidas das demonstrações não inclui a descoberta). |

Origem dos dados enviados pela plataforma: `local` (dado do usuário). Continua não havendo fonte em rede.

## Limitações

- Não há fonte pública em rede. Acrescentar uma (por exemplo, dados abertos de CNPJ) exige escolher a fonte,
  conferir licença e termos de uso, e liberar o host no ambiente — decisão do proprietário.
- A classificação por termos ignora negação imediata ("sem multa", "no complaints", até uma palavra entre a
  negação e o termo), mas não entende contexto mais amplo nem ironia.
- A deduplicação depende das categorias: o mesmo problema descrito com palavras de categorias diferentes gera dois achados.
