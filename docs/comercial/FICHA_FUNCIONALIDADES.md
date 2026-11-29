# Ficha de funcionalidades

Legenda de estado: **V** = concluído e validado por testes automatizados (contra simulador quando envolve provedor) ·
**R** = falta validação com provedor real · **F** = falta validação em máquina física.

| Área | Funcionalidade | Estado |
|---|---|---|
| Instalação | scripts de partida Windows (`.bat`), macOS (`.command`), Linux (`.sh`); `maestro doctor` | V (Linux físico); F (Windows/macOS, só CI) |
| Conta | cadastro, senha scrypt, 2FA TOTP, sair de todos os dispositivos, troca de senha, exclusão | V |
| Provedores | OpenAI, Anthropic, Google Gemini, DeepSeek, xAI — conectar e testar, listar modelos, trocar chave | V, R |
| Execução | individual, paralelo, sequencial, revisão cruzada, consolidação, equipes salvas | V, R |
| Ao vivo | streaming das respostas e cancelamento (fecha a conexão; custo parcial marcado como desconhecido) | V, R |
| Comparação | similaridade textual e números divergentes, sem IA | V |
| Roteamento | estratégias equilibrada, menor custo, menor latência, qualidade, confiabilidade, pesos próprios, especialidade, exploração opcional | V (simulado) |
| Avaliação | 👍/👎 por resposta alimenta o roteador | V |
| Custos | preço cadastrado pelo usuário × tokens; custo desconhecido explícito; consumo por modelo | V, R |
| Orçamento | limite por execução, diário e mensal, com reserva atômica entre execuções simultâneas | V |
| Planos | divisão automática da tarefa em subtarefas com dependências, revisão antes de executar | V, R |
| Workflows | etapas de modelo, condição, aprovação humana; persistência; retomada após reinício | V |
| Memória | projetos com notas e resultados, retenção configurável | V |
| Dados | exportação sem chaves; backup e restauração verificados; relatório de diagnóstico sem segredos | V |
| Segurança | ver [AUDITORIA_DISTRIBUICAO.md](../AUDITORIA_DISTRIBUICAO.md) | V |
