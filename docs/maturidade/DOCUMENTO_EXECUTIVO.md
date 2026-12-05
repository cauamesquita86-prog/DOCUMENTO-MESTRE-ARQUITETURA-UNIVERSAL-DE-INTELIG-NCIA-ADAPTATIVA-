# Maestro — documento executivo (2026-12-05)

**1. O que o Maestro realmente faz?** Escolhe, para cada tarefa, qual especialista (modelo ou serviço) usar, com
base no resultado observado de qualidade, custo e latência; muda a escolha quando um especialista piora ou cai;
audita o juiz automático que avalia as respostas; registra cada decisão com evidência encadeada por hash; isola os
dados de cada empresa.

**2. O que já foi implementado?** Roteador adaptativo, auditoria do juiz (Beta, CUSUM opcional com desligamento
imediato), memória persistente com retenção e compactação, fila durável com efeitos externos no máximo uma vez,
servidor HTTP com controles de entrada, `/metrics`, liveness/readiness, plataforma multiempresa com trials, orçamento,
exportação e exclusão completas, ponte para IAs externas com controle de custo.

**3. O que foi validado?** Por testes locais (1361 aprovados, 9 pulados) e CI multiplataforma: isolamento entre
empresas por HTTP (inclusive concorrência e reinício), exclusão sem resíduo, custo nunca zero após falha que pode ter
sido cobrada, nenhum efeito repetido após queda, cadeia de evidências íntegra com 8 processos, memória estável até
1 milhão de episódios (33 MB de RAM, 21 MB de disco com limite).

**4. O que foi apenas simulado?** Todo ganho de qualidade: especialistas, juízes, empresas e tarefas da
demonstração B2B são sintéticos. A avaliação adversarial também é simulada.

**5. O que depende de provedores externos?** Qualquer resultado com modelos reais, custo real, latência real e
contratos de API reais. Nenhuma chamada paga foi feita.

**6. O que pode ser testado hoje?** `python -m pytest`, `python scripts/demo_b2b.py`,
`python scripts/adversarial_eval.py`, `python scripts/stress_memory.py`, o servidor local — tudo sem rede e sem custo.

**7. O que não deve ser utilizado em produção?** O CUSUM (desligado por padrão); a memória sem limite em volume alto
(verificação na abertura de 16,5 s em 1 M); qualquer implantação com vários hosts (SQLite local); uso com dados reais
de clientes sem contrato, DPA e revisão de segurança independente.

**8. Quais são os limites conhecidos?** Um host; ~11–13 mil episódios/s por processo; sem PostgreSQL; sem
organizações com vários usuários e SSO; sem cobrança automática.

**9. Quais riscos permanecem?** Juiz que conhece a regra de liberação não é contido (~128 mentiras aceitas por 1000
auditorias, igual a não ter defesa); vantagem do Maestro só aparece quando o sinal de qualidade muda ou é manipulado —
em 6 de 10 cenários B2B ele perde para regras fixas; nenhuma evidência com clientes reais.

**10. Próximos marcos técnicos?** Auditoria aleatória com segredo; backend PostgreSQL; piloto com provedor real sob
teto financeiro autorizado; organizações, papéis e SSO; perfis formais de ambiente.
