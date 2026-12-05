"""Barreira de tempo para ferramentas executadas pelo MACS (P-23).

Python não interrompe threads. Quando uma ferramenta do MACS estoura ``step_timeout_s``, a thread continua; antes
desta barreira ela podia, DEPOIS do prazo, enviar novas chamadas a provedores, gravar ou apagar memória e iniciar
validações. Agora o MACS associa um evento de parada ao contexto da execução (``contextvars``) e o aciona no prazo;
os pontos que produzem efeito (envio a provedor, retentativa, escrita/exclusão de memória, início e espera de
validação MAVE) chamam ``check()`` e recusam continuar.

Garantia e limite, ditos com precisão:
* nenhuma NOVA ação com efeito começa depois do prazo dentro da execução expirada (inclusive em threads filhas criadas
  com ``bind``);
* uma requisição HTTP já enviada não é desfeita: o provedor pode concluir e cobrar (o registro diz "custo
  desconhecido"); por isso a barreira também fecha o fluxo em andamento quando o provedor transmite (``cancel``);
* isolamento em processo (``maestro.isolation``) foi avaliado e não adotado aqui: as ferramentas precisam do banco,
  do cofre e do estado da plataforma em memória, e matar o processo não desfaz o que já foi enviado — a barreira dá
  a mesma garantia útil (nada novo após o prazo) sem duplicar estado.
"""

from __future__ import annotations

import contextvars
import threading
from typing import Any, Callable

_STOP: contextvars.ContextVar[threading.Event | None] = contextvars.ContextVar("maestro_macs_fence", default=None)


class FenceExpired(RuntimeError):
    """Tempo limite do MACS esgotado: nenhuma nova ação com efeito é iniciada."""


def event() -> threading.Event | None:
    return _STOP.get()


def check(what: str) -> None:
    ev = _STOP.get()
    if ev is not None and ev.is_set():
        raise FenceExpired(f"tempo limite do MACS esgotado: '{what}' não foi iniciado")


def run_fenced(fn: Callable[[], Any], stop: threading.Event) -> Callable[[], Any]:
    """Devolve uma função que executa ``fn`` com ``stop`` como barreira do contexto."""
    ctx = contextvars.copy_context()
    ctx.run(_STOP.set, stop)
    return lambda: ctx.run(fn)


def bind(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Propaga a barreira atual para outra thread (``ThreadPoolExecutor`` não copia o contexto sozinho)."""
    ctx = contextvars.copy_context()

    def wrapped(*a, **k):
        return ctx.copy().run(fn, *a, **k)
    return wrapped
