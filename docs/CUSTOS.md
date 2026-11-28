# Custos e orçamento

* **Preços não são inventados.** O custo só é calculado quando há **preço cadastrado por você** (US$ por milhão de
  tokens de entrada e de saída) **e** o provedor informa os tokens da chamada. Caso contrário: "desconhecido".
* **Estimativa antes de executar:** caracteres do prompt ÷ 3 (conservador) × preço de entrada + `max_tokens` × preço de
  saída, para cada chamada planejada (inclui revisões e consolidação).
* **Limites:** por execução, diário e mensal. Se a estimativa estourar um limite, a execução nem começa.
* **Preço desconhecido:** por padrão, pede confirmação explícita (desligável em Consumo).
* **Falhas e retentativas** não geram custo calculado. Atenção: o provedor pode cobrar tentativas que falharam do
  lado dele; os valores do MAESTRO **não são a sua fatura** — confira no console do provedor.
* **Consumo:** por modelo e provedor (chamadas, falhas, tokens, US$ calculado, latência), últimas 24 h e 30 dias, e o
  número de chamadas sem custo conhecido.
