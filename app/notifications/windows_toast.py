"""Bildirim göstericileri.

- `WindowsToastNotifier`: Windows 10/11 bildirim merkezi (winotify). "İlanı Gör"
  ve "Takvime Ekle" düğmeleri tarayıcıyı / takvim uygulamasını açar.
- `QtTrayNotifier`: sistem tepsisi balonu (Windows dışı veya winotify yoksa);
  tıklanınca uygulamada fırsat detayı açılır.
- `LogNotifier`: arayüzsüz çalışma ve testler; yalnızca loglar.

Gösterici hata fırlatırsa bildirim kaybolmaz: `delivery_error` alanına yazılır ve
geçmişte görünür. Not: winotify bildirimi PowerShell ile gösterir ve PowerShell'in
kendi içindeki hataları Python'a yansımaz; bu durum tespit edilemez.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

import config
from app.core.logger import get_logger

log = get_logger("notifier")


@dataclass
class Toast:
    title: str
    body: str
    priority: str
    opportunity_id: int | None = None
    url: str | None = None
    calendar_file: Path | None = None
    notification_id: int | None = None
    extra: dict = field(default_factory=dict)


class Notifier(Protocol):
    name: str

    def show(self, toast: Toast) -> None: ...


class LogNotifier:
    name = "log"

    def __init__(self) -> None:
        self.shown: list[Toast] = []

    def show(self, toast: Toast) -> None:
        self.shown.append(toast)
        log.info("BİLDİRİM [%s] %s — %s", toast.priority, toast.title, toast.body.replace("\n", " | "))


class QtTrayNotifier:
    """QSystemTrayIcon üzerinden balon bildirimi. Ana iş parçacığında çağrılmalıdır."""

    name = "tray"

    def __init__(self, tray, on_click: Callable[[int], None] | None = None) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        self.tray = tray
        self._icons = {"critical": QSystemTrayIcon.MessageIcon.Critical,
                       "high": QSystemTrayIcon.MessageIcon.Warning}
        self._default = QSystemTrayIcon.MessageIcon.Information
        self._last_id: int | None = None
        if on_click is not None:
            tray.messageClicked.connect(lambda: self._last_id is not None and on_click(self._last_id))

    def show(self, toast: Toast) -> None:
        self._last_id = toast.opportunity_id
        self.tray.showMessage(toast.title, toast.body, self._icons.get(toast.priority, self._default), 10000)


class WindowsToastNotifier:
    name = "windows"

    def __init__(self, icon_path: Path | None = None) -> None:
        from winotify import Notification, audio  # yalnızca Windows'ta kurulur

        self._Notification = Notification
        self._audio = audio
        self.icon = str(icon_path) if icon_path and icon_path.exists() else ""

    def show(self, toast: Toast) -> None:
        # app_id, kayıt defterine yazılan AppUserModelID ile aynı olmalı (bkz. core/windows_integration.py).
        n = self._Notification(app_id=config.APP_ID, title=toast.title, msg=toast.body, icon=self.icon,
                               duration="long" if toast.priority in ("critical", "high") else "short")
        if toast.url:
            n.add_actions(label="İlanı Gör", launch=toast.url)
        if toast.calendar_file:
            n.add_actions(label="Takvime Ekle", launch=toast.calendar_file.resolve().as_uri())
        if toast.priority == "critical":
            n.set_audio(self._audio.Reminder, loop=False)
        n.show()


def choose_notifier(tray=None, on_click: Callable[[int], None] | None = None,
                    icon_path: Path | None = None) -> Notifier:
    """Windows'ta winotify, değilse sistem tepsisi, o da yoksa log."""
    if sys.platform == "win32":
        try:
            return WindowsToastNotifier(icon_path)
        except Exception as e:  # noqa: BLE001
            log.warning("Windows bildirimleri kullanılamıyor (%s); tepsi balonuna geçiliyor.", e)
    if tray is not None:
        return QtTrayNotifier(tray, on_click)
    return LogNotifier()
