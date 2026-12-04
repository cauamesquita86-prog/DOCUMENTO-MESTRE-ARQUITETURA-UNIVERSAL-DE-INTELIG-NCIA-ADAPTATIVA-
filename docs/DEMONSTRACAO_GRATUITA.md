# Demonstração gratuita com tempo limitado

Código: `src/maestro/platform/trials.py`, rotas em `app.py`, página do cliente em `web/demo.html` / `demo.js`, seção
"Demonstrações" na plataforma. Esquema do banco: versão 7 (tabela `trials`).

## Fluxo
1. **Dono** (conta comum) cria a demonstração: organização, duração (5–120 min; ex.: 20–50), teto de operações e
   **pacote** (título, resumo, itens, oferta).
2. O sistema gera um **convite de uso único** (válido 7 dias; só o hash é guardado; mostrado uma única vez).
3. O **potencial cliente** abre `/demo#<convite>`. O resgate cria uma **conta descartável** (plano `trial`) e o
   relógio começa. O convite sai da barra de endereço.
4. Durante o tempo: vê o pacote, com a natureza de cada item, e experimenta um espaço isolado de anotações.
5. Ao fim: qualquer rota responde com a **oferta de conversão**: o que foi demonstrado, benefícios medidos,
   benefícios ainda não medidos e a versão completa. Após 1 h de carência a conta e os dados são apagados.

## Regras de honestidade do pacote
Cada item declara tipo (`problema`, `causa`, `solução`, `funcionalidade`, `resultado`, `benefício`, `risco`,
`limitação`) e natureza (`fato`, `declaração`, `inferência`, `hipótese`, `simulado`, `estimado`, `medido`,
`desconhecido`).
- `fato`, `declaração` e `medido` exigem fonte.
- Benefício só pode ser `estimado`, `simulado` ou `medido`.
- A tela final separa benefícios medidos dos ainda não medidos.

## Segurança
| Controle | Como |
|---|---|
| Isolamento entre clientes | uma conta por demonstração; o mesmo filtro por `user_id` de toda a plataforma |
| Acesso limitado | lista fechada de rotas (pacote, anotações); todo o resto 403 — sem chaves, chamadas pagas, exportação, autonomia |
| Tempo | verificado no servidor a cada requisição, não no navegador |
| Teto de operações | contador atômico por demonstração (429 ao atingir) |
| Convite | aleatório, uso único com troca de estado atômica (resgates simultâneos abrem uma só), expira, hash no banco |
| Abuso | limitador de autenticação no resgate; no máximo 20 demonstrações abertas por dono; dono pode revogar |
| Limpeza | conta e dados apagados após a carência; excluir a conta do dono apaga suas demonstrações |
| Auditoria | criação, resgate e revogação no registro do dono |

## Limitações (sem exagero)
- O conteúdo do pacote é **preparado pelo dono**. A geração automática a partir do modelo digital da organização
  depende do módulo de investigação e laboratório (planejado, ainda não implementado).
- A parte interativa hoje é o espaço de anotações. Funcionalidades específicas de cada solução entram quando o
  laboratório existir.
- Não há pagamento nem contratação; a conversão é informativa (oferta e contato).

## Testes
- `tests/test_trials.py` (7):
  - regras do pacote;
  - fluxo completo com rotas fechadas, isolamento, teto e conversão;
  - limpeza;
  - revogação;
  - limites e convites inválidos ou expirados;
  - resgate concorrente;
  - exclusão do dono.
- `tests/test_trials_ui.py` (1, navegador real): o dono cria, o cliente usa, o tempo acaba e a conversão aparece.
