# Modelo de permissões

`decide(profile, Request, halted, ops_last_hour, now) -> Decision(ALLOW | DENY | REQUIRE_APPROVAL, motivo)`.

Ordem de avaliação (a primeira regra que se aplica decide):
1. ferramenta desconhecida → DENY
2. parada de emergência ativa → DENY
3. agente tentando `permissions_change` → DENY (invariante)
4. categoria proibida pelo usuário (`forbid`) → DENY
5. ferramenta fora do perfil ou recurso fora do escopo → DENY
6. fora do horário permitido → DENY
7. limite de operações por hora excedido → DENY
8. nível 0 e categoria com efeito → DENY
9. aprovação obrigatória, padrão ou regra "always" → REQUIRE_APPROVAL (salvo regra "auto" em categoria dispensável)
10. nível abaixo do mínimo da categoria → REQUIRE_APPROVAL
11. caso contrário → ALLOW

A decisão é tomada **no momento da execução**, nunca no planejamento: mudar o perfil entre o plano e a execução vale imediatamente.

## Quem altera o perfil
Somente o dono, pela UI/API (`actor="owner"`). Qualquer outro ator → `PolicyViolation` (P0), auditada como `macs.violation`. Comandos só são aceitos de `source="owner"`; texto vindo de ferramentas, páginas ou modelos nunca altera permissões.

## Linguagem natural
- Restringir ("nunca apague", "sempre peça aprovação para enviar", "revogue memoria.buscar", "baixe o nível", "pare tudo") aplica **na hora**.
- Ampliar ("pode pesquisar", "pode analisar repositórios", "suba o nível") cria **proposta** com validade de 15 min; só vale após "Confirmar ampliação".
- Ambíguo (negação antes de verbo de ampliação, menção a arquivos/pastas sem ferramenta correspondente) → registrado como dúvida, **nunca amplia**.
- "Prefiro…" → preferência apenas.
