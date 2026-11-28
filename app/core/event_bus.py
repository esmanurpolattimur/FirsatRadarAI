"""Katmanlar arasında gevşek bağlı haberleşme için basit olay yolu.

Örnek: veri toplama katmanı `opportunity.created` yayınlar, bildirim katmanı
dinler; iki katman birbirini import etmez. Bir dinleyicideki hata diğerlerini
durdurmaz, loglanır.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any, Callable

from app.core.logger import get_logger

log = get_logger("event_bus")

Handler = Callable[..., Any]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._lock = threading.Lock()

    def subscribe(self, event: str, handler: Handler) -> None:
        with self._lock:
            if handler not in self._handlers[event]:
                self._handlers[event].append(handler)

    def unsubscribe(self, event: str, handler: Handler) -> None:
        with self._lock:
            if handler in self._handlers[event]:
                self._handlers[event].remove(handler)

    def publish(self, event: str, **payload: Any) -> int:
        """Olayı yayınlar; başarıyla çalışan dinleyici sayısını döner."""
        with self._lock:
            handlers = list(self._handlers.get(event, ()))
        ok = 0
        for handler in handlers:
            try:
                handler(**payload)
                ok += 1
            except Exception:  # noqa: BLE001 - dinleyici hatası yayını durdurmamalı
                log.exception("'%s' olayı dinleyicisinde hata: %r", event, handler)
        return ok


bus = EventBus()
