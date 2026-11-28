# FAQ rápido

Perguntas técnicas aprofundadas: [docs/FAQ.md](docs/FAQ.md).

**O Maestro é uma IA?** Não. É uma biblioteca que decide *qual* especialista (ferramenta, serviço ou, no futuro, modelo de IA) deve resolver cada tarefa, e lida com as falhas deles.

**A demonstração usa ChatGPT, Claude ou outro LLM?** Não. Usa um solucionador exato determinístico, variantes que falham de propósito e especialistas simulados. Os adaptadores para APIs de LLM existem, mas não foram validados com provedores reais.

**Então o que é real?** O núcleo inteiro: roteamento, timeouts que matam processos, circuit breaker, reinício, memória com cadeia de hash. Os processos que você vê nos cenários são processos de verdade do sistema operacional.

**Preciso de chave de API ou conta?** Não.

**Existe uma versão online?** Ainda não. Veja [PUBLIC_DEMO.md](PUBLIC_DEMO.md).

**Posso usar em produção?** Não. É uma prova de conceito (v0.3) sem licença definida.

**Posso contribuir?** Issues sim. PRs de código só poderão ser incorporados depois que houver licença ([CONTRIBUTING.md](CONTRIBUTING.md)).
