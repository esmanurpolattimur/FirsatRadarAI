"""Uzun süren işleri arayüzü dondurmadan çalıştırır ve olay yolunu Qt'ye bağlar."""

from __future__ import annotations

from typing import Any, Callable

import threading

from PySide6.QtCore import QObject, Signal

from app.core.event_bus import bus


class TaskThread(QObject):
    """Uzun işi Python daemon iş parçacığında çalıştırır; sonucu Qt sinyaliyle ana iş parçacığına
    iletir. QThread yerine daemon iş parçacığı kullanılır: tarama sürerken uygulamadan çıkılırsa
    "QThread: Destroyed while thread is still running" çökmesi olmaz, iş sessizce sonlanır."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.fn = fn
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="ui-task", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            result = self.fn()
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))
            return
        self.succeeded.emit(result)

    def isRunning(self) -> bool:  # noqa: N802 - QThread ile uyumlu ad
        return self._thread is not None and self._thread.is_alive()

    def wait(self, msecs: int = 0) -> bool:
        if self._thread is not None:
            self._thread.join(msecs / 1000 if msecs else None)
        return not self.isRunning()


class EventBridge(QObject):
    """Arka plan iş parçacıklarından gelen olayları ana iş parçacığına taşır."""

    scan_finished = Signal(object)
    data_changed = Signal()
    matches_updated = Signal()
    notifications_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._handlers = {
            "scan.finished": lambda summary, **_: self.scan_finished.emit(summary),
            "opportunity.created": lambda **_: self.data_changed.emit(),
            "opportunity.updated": lambda **_: self.data_changed.emit(),
            "matches.updated": lambda **_: self.matches_updated.emit(),
            "notifications.changed": lambda **_: self.notifications_changed.emit(),
            "applications.changed": lambda **_: self.data_changed.emit(),
            "predictions.updated": lambda **_: self.data_changed.emit(),
        }
        for event, handler in self._handlers.items():
            bus.subscribe(event, handler)

    def close(self) -> None:
        for event, handler in self._handlers.items():
            bus.unsubscribe(event, handler)
