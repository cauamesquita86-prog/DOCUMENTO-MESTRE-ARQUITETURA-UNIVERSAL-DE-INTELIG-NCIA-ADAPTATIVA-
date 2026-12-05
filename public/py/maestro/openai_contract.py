"""Contrato do corpo de ``POST /chat/completions`` — fonte única para os três clientes HTTP.

Usado por ``adapters.OpenAICompatibleBackend`` (núcleo), ``platform.providers.Provider`` (plataforma, inclui
Azure) e ``bridge`` (ponte OpenAI / multi-IA). Cada cliente mantém seu transporte, autenticação e tratamento de
erros; só a forma do corpo é compartilhada, para que uma correção de contrato não precise ser repetida (N-01/N-03).

Fonte (documentação oficial consultada em 2026-12-04): ``max_tokens`` está obsoleto em favor de
``max_completion_tokens`` e não é compatível com modelos de raciocínio; ``max_completion_tokens`` inclui os tokens
de raciocínio. ``gpt-6.1-terra`` aceita ``reasoning.effort`` = ``none``…``max``.
"""

from __future__ import annotations

from typing import Any

# Modelos de raciocínio em que o MAESTRO desliga o raciocínio (o teto pequeno precisa produzir texto visível) e não
# envia ``temperature``, cuja aceitação nesses modelos não está documentada.
REASONING_NONE = frozenset({"gpt-6.1-terra"})


def generation_kwargs(model: str) -> dict[str, Any]:
    """Parâmetros de geração por modelo."""
    if model in REASONING_NONE:
        return {"reasoning_effort": "none"}
    return {"temperature": 0}


def limit_field(official_openai: bool, max_tokens: int, reasoning_effort: str | None = None) -> dict[str, Any]:
    """Campo de limite de saída: ``max_completion_tokens`` na API oficial da OpenAI, ``max_tokens`` nos demais
    (DeepSeek, xAI, Azure, servidores compatíveis)."""
    if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
        raise ValueError("max_tokens deve ser inteiro >= 1")
    if not official_openai:
        return {"max_tokens": max_tokens}
    out: dict[str, Any] = {"max_completion_tokens": max_tokens}
    if reasoning_effort is not None:
        out["reasoning_effort"] = reasoning_effort
    return out
