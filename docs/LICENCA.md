# Escolha de licença (decisão pendente)

O documento-mestre pede "licença definida conscientemente" e prevê
exploração comercial por serviços hospedados, integrações e aplicações.
Esta decisão é do autor; abaixo, um resumo das opções mais comuns.

| Licença | Permite uso comercial por terceiros | Obriga abrir modificações | Serviço hospedado (SaaS) por terceiros | Patentes |
|---|---|---|---|---|
| **Apache-2.0** | Sim | Não | Livre | Concessão explícita de patentes |
| **MIT** | Sim | Não | Livre | Silenciosa |
| **MPL-2.0** | Sim | Só arquivos modificados | Livre | Concessão explícita |
| **AGPL-3.0** | Sim | Sim, inclusive via rede | Precisa publicar o código modificado | Concessão explícita |
| **BSL 1.1 / FSL** (source-available) | Restrito por período | — | Pode ser proibido | Varia; converte para aberta após prazo |

Modelos frequentemente usados com exploração comercial própria:

* **Apache-2.0 + serviços/produto hospedado:** máxima adoção; concorrentes
  podem hospedar o mesmo código.
* **AGPL-3.0 + licença comercial dupla:** protege contra SaaS concorrente
  fechado; reduz adoção corporativa.
* **Núcleo aberto (Apache) + módulos comerciais fechados** (*open core*).

Até a decisão, o repositório fica sem arquivo LICENSE (todos os direitos
reservados), o que impede, legalmente, contribuições e reutilização externas.
Recomenda-se decidir antes de divulgar o repositório e de aceitar
contribuições. Isto não é aconselhamento jurídico.
