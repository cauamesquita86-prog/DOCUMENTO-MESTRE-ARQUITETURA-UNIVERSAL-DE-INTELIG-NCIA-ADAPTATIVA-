# Memória persistente

* **Projetos** isolam a memória (e cada usuário só vê os seus). Retenção opcional em dias por projeto.
* **O que entra:** notas que você escreve e, se marcar "guardar resultado", a resposta consolidada da execução, com a
  origem ("execução #N"). Nada é guardado sem o seu pedido.
* **O que sai:** com "consultar memória", só os **5 trechos mais relevantes** para a tarefa (até 4000 caracteres no
  total), pela sobreposição de termos ponderada pela raridade e um pequeno bônus de recência. Os trechos vão ao modelo
  como dados delimitados, com origem; a resposta lista quais itens foram usados.
* **Controle:** ver, apagar item, apagar projeto (apaga toda a memória dele), exportar tudo, excluir a conta.
  Itens expirados nunca são recuperados e são apagados (`python -m maestro platform-admin purge`).

Limitação: a busca é lexical (palavras), não semântica por embeddings: sinônimos sem palavras em comum não são achados.
