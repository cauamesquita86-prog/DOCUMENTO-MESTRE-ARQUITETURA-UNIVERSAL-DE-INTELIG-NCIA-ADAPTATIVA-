---
description: Roundtrip do AI_EXTERNAL_BRIDGE. Sem argumentos usa o SIMULADOR (--simulate). Real exige --max-usd, --price-in/--price-out conferidos e --confirm-paid e autorização explícita do responsável.
---
Execute exatamente `python -m maestro ai-bridge roundtrip-test $ARGUMENTS` (se $ARGUMENTS estiver vazio, use `--simulate`) a partir da raiz do repositório (com `PYTHONPATH=src` se o pacote não estiver instalado) e relate a saída sem reinterpretar os estados.

Regras: não peça chaves no chat; não acrescente `--confirm-paid` por conta própria; resultado SIMULADO nunca é comunicação real.
