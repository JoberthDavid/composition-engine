"""
Executor compartilhado pelo processo para as chamadas HTTP em paralelo.

Regra de uso: só tarefas "folha" (uma chamada HTTP que não espera outra
tarefa) são enviadas para este executor. Quem espera os resultados é a
thread da requisição, nunca uma thread do executor. Assim o executor não
trava mesmo com todas as threads ocupadas.
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, TypeVar


IO_MAX_WORKERS = 32

T = TypeVar("T")

_executor = ThreadPoolExecutor(
    max_workers=IO_MAX_WORKERS,
    thread_name_prefix="manifold-io",
)


def submit(
    fn: Callable[..., T],
    /,
    *args: Any,
    **kwargs: Any,
) -> Future[T]:
    """Agenda uma chamada HTTP no executor compartilhado."""

    return _executor.submit(fn, *args, **kwargs)
