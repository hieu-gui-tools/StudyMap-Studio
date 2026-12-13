"""Thread-safe TaskCoordinator and throttled cancellable QRunnable worker."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal


class WorkerSignals(QObject):
    progress = Signal(int, str)  # percent, message
    finished = Signal(object)
    error = Signal(str)


class BackgroundWorker(QRunnable):
    """Reusable cancellable worker with >=200ms progress signal throttling."""

    def __init__(
        self,
        fn: Callable[[threading.Event, Callable[[int, str], None]], Any],
        stop_event: threading.Event | None = None,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._fn = fn
        self.stop_event = stop_event or threading.Event()
        self.signals = WorkerSignals()
        self._last_emit = 0.0

    def emit_progress(self, percent: int, message: str, force: bool = False) -> None:
        now = time.monotonic()
        if force or (now - self._last_emit) >= 0.20:
            self._last_emit = now
            self.signals.progress.emit(percent, message)

    def run(self) -> None:
        try:
            result = self._fn(self.stop_event, self.emit_progress)
            if not self.stop_event.is_set():
                self.signals.finished.emit(result)
        except Exception as exc:
            if not self.stop_event.is_set():
                self.signals.error.emit(str(exc))


class TaskCoordinator:
    """Central RLock coordinator preventing overlapping tasks or conflicting path access."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._active_tasks: set[str] = set()
        self._active_paths: set[str] = set()
        self._stop_events: dict[str, threading.Event] = {}

    def try_acquire_task(self, task_name: str) -> threading.Event | None:
        with self._lock:
            if task_name in self._active_tasks:
                return None
            self._active_tasks.add(task_name)
            evt = threading.Event()
            self._stop_events[task_name] = evt
            return evt

    def release_task(self, task_name: str) -> None:
        with self._lock:
            self._active_tasks.discard(task_name)
            self._stop_events.pop(task_name, None)

    def try_acquire_path(self, path_str: str) -> bool:
        key = path_str.lower()
        with self._lock:
            if key in self._active_paths:
                return False
            self._active_paths.add(key)
            return True

    def release_path(self, path_str: str) -> None:
        key = path_str.lower()
        with self._lock:
            self._active_paths.discard(key)

    def cancel_all(self) -> None:
        with self._lock:
            for evt in self._stop_events.values():
                evt.set()
