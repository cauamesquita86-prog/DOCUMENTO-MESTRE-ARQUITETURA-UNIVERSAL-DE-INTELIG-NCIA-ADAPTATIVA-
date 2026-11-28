# Escolha de licença (decisão pendente do proprietário)

Situação: o repositório é público e **não tem licença**. Juridicamente, isso significa "todos os direitos reservados". Qualquer pessoa pode ver o código, mas não tem permissão para usá-lo, copiá-lo, modificá-lo ou redistribuí-lo. Também não há base legal para aceitar contribuições externas.

Para publicar o site **não é preciso escolher a licença agora**: o site expõe o código, mas não concede direitos sobre ele.

## Comparação

| Licença | Uso comercial por terceiros | Obrigação ao modificar/redistribuir | SaaS concorrente com o código | Patentes | Adequação ao objetivo da TAKIMISHI |
|---|---|---|---|---|---|
| **MIT** | livre | manter o aviso de copyright | livre | silenciosa | máxima adoção; nenhuma proteção comercial |
| **Apache-2.0** | livre | aviso, NOTICE, indicar mudanças | livre | concessão explícita e retaliação | máxima adoção, com proteção de patentes; padrão corporativo |
| **GPL-3.0** | livre | redistribuições devem abrir o código | permitido **sem** abrir o código (SaaS não é distribuição) | concessão explícita | pouca proteção para um produto web |
| **AGPL-3.0** | livre | abrir o código, **inclusive quando usado via rede** | concorrente precisa publicar as modificações | concessão explícita | protege contra SaaS fechado; afasta parte das empresas; permite licença dupla |
| **Proprietária / source-available** (ex.: BSL 1.1, PolyForm Noncommercial) | proibido ou restrito | definido por você | proibido | definido por você | máxima proteção; não é "código aberto" pela definição OSI; reduz a contribuição externa |

## Modelos de negócio frequentes

1. **Apache-2.0 + produto hospedado/serviços:** a reputação é a vitrine; a receita vem da operação.
2. **AGPL-3.0 + licença comercial dupla:** quem não quer abrir o código paga. Exige que todos os contribuidores cedam direitos (CLA).
3. **Open core:** núcleo Apache-2.0 e módulos empresariais proprietários.
4. **Source-available com conversão futura** (BSL): fechado comercialmente por N anos, depois aberto.

## Pontos para decidir

* O objetivo principal é **reputação técnica e adoção** (Apache-2.0) ou **impedir exploração comercial por terceiros** (AGPL ou proprietária)?
* Cada projeto da TAKIMISHI pode ter licença própria. A escolha do Maestro não obriga as demais.
* Dependências: nenhuma de execução. O Pyodide (MPL-2.0) é carregado do CDN pelo navegador e não é redistribuído. Nada aqui é incompatível com qualquer das opções.

Isto não é aconselhamento jurídico. Para a decisão final, recomenda-se um advogado de propriedade intelectual.
