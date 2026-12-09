"""Background task runner for non-blocking ManageSieve network operations."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(Exception)


class _TaskRunnable(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._fn = fn
        self.signals = _WorkerSignals()

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:
            self.signals.failed.emit(exc)
        else:
            self.signals.finished.emit(result)


def run_async(
    fn: Callable[[], Any],
    on_success: Callable[[Any], None],
    on_error: Callable[[Exception], None],
    parent: QObject | None = None,
) -> None:
    """Execute fn in the global QThreadPool and invoke callbacks on the GUI thread."""
    task = _TaskRunnable(fn)
    if parent is not None:
        task.signals.setParent(parent)
    task.signals.finished.connect(on_success)
    task.signals.failed.connect(on_error)
    QThreadPool.globalInstance().start(task)
