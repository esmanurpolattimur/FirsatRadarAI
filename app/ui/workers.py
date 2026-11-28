"""Uzun süren işleri arayüzü dondurmadan çalıştırır ve olay yolunu Qt'ye bağlar."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QThread, Signal

from app.core.event_bus import bus


class TaskThread(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.fn = fn

    def run(self) -> None:  # arka plan iş parçacığı
        try:
            self.succeeded.emit(self.fn())
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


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
