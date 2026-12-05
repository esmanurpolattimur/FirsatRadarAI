"""Yeni sürüm penceresi: sürüm notlarını gösterir, paketi indirip doğrular ve uygulamayı yeniden başlatır."""

from __future__ import annotations

import sys

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout, QWidget,
)

import config
from app.core import updater
from app.core.updater import UpdateError, UpdateInfo
from app.ui import theme as t
from app.ui.components.widgets import PastelBlock, StarBadge, TextLabel
from app.ui.workers import TaskThread

INSTALLED = "installed"
SKIPPED = "skipped"
LATER = "later"
OPENED_PAGE = "opened_page"


class _Progress(QObject):
    changed = Signal(int, int)  # indirilen, toplam (bilinmiyorsa 0)


class UpdateDialog(QDialog):
    def __init__(self, info: UpdateInfo, parent: QWidget | None = None, *, self_update: bool | None = None,
                 on_skip=None, quit_app=None) -> None:
        super().__init__(parent)
        self.info = info
        self.choice = LATER
        self.self_update = updater.can_self_update() if self_update is None else self_update
        self._on_skip = on_skip
        self._quit_app = quit_app or QApplication.quit
        self._task: TaskThread | None = None
        self.setWindowTitle("Güncelleme")
        self.setModal(True)
        self.setMinimumWidth(560)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        block = PastelBlock(t.MINT, radius=28, margins=26)
        outer.addWidget(block)

        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(StarBadge("Yeni", "#FFFFFF", 70, rotation=-10, font_pt=10))
        title = QLabel(f"FırsatRadar AI {info.version} hazır")
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 20pt; font-weight: 500;")
        head.addWidget(title, 1)
        block.body.addLayout(head)

        if self.self_update:
            text = (f"Şu an {config.APP_VERSION} sürümünü kullanıyorsun. Güncelleme indirilip doğrulanır, "
                    "uygulama kısa süreliğine kapanıp yeni sürümle yeniden açılır. Profilin, ilanların ve "
                    "başvuruların korunur.")
        elif getattr(sys, "frozen", False):
            text = (f"Şu an {config.APP_VERSION} sürümünü kullanıyorsun. Bu sistemde otomatik kurulum "
                    "desteklenmiyor; yeni sürümü sürüm sayfasından indirebilirsin.")
        else:
            text = (f"Şu an {config.APP_VERSION} sürümünü kaynak koddan çalıştırıyorsun. Güncellemek için "
                    "proje klasöründe `git pull` çalıştır ve uygulamayı yeniden aç.")
        body = TextLabel(text)
        body.setWordWrap(True)
        block.body.addWidget(body)

        if info.notes:
            notes = QTextBrowser()
            notes.setOpenExternalLinks(True)
            notes.setMarkdown(info.notes[:6000])
            notes.setMaximumHeight(180)
            block.body.addWidget(notes)

        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.hide()
        block.body.addWidget(self.progress)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.hide()
        block.body.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.skip_btn = QPushButton("Bu sürümü atla")
        self.skip_btn.clicked.connect(self._skip)
        self.later_btn = QPushButton("Sonra")
        self.later_btn.clicked.connect(self.reject)
        self.page_btn = QPushButton("Sürüm sayfası")
        self.page_btn.clicked.connect(self._open_page)
        self.install_btn = QPushButton("Şimdi güncelle")
        self.install_btn.setObjectName("Primary")
        self.install_btn.clicked.connect(self.start_install)
        buttons.addWidget(self.skip_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.later_btn)
        buttons.addWidget(self.page_btn)
        if self.self_update and info.asset_url:
            buttons.addWidget(self.install_btn)
            self.install_btn.setDefault(True)
        else:
            self.install_btn.hide()
            self.page_btn.setObjectName("Primary")
            self.page_btn.setDefault(True)
        block.body.addSpacing(6)
        block.body.addLayout(buttons)

    # ------------------------------------------------------------------ #
    def _skip(self) -> None:
        if self._on_skip:
            self._on_skip(self.info.version)
        self.choice = SKIPPED
        self.reject()

    def _open_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.info.page_url or updater.RELEASES_PAGE))
        self.choice = OPENED_PAGE
        self.accept()

    def _set_busy(self, busy: bool) -> None:
        for b in (self.skip_btn, self.later_btn, self.install_btn):
            b.setEnabled(not busy)

    def start_install(self) -> None:
        self._set_busy(True)
        self.progress.setRange(0, 0)
        self.progress.show()
        self._show_status("Güncelleme indiriliyor…")
        prog = _Progress(self)
        prog.changed.connect(self._on_progress)
        info = self.info

        def work():
            zip_path = updater.download_update(info, progress=lambda d, tot: prog.changed.emit(d, tot or 0))
            return updater.prepare_install(zip_path)

        self._task = TaskThread(work, self)
        self._task.succeeded.connect(self._on_ready)
        self._task.failed.connect(self._on_failed)
        self._task.start()

    def _on_progress(self, done: int, total: int) -> None:
        if total:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(1000 * done / total))
            self.progress.setFormat(f"{done / 1e6:.1f} / {total / 1e6:.1f} MB")
        else:
            self.progress.setFormat(f"{done / 1e6:.1f} MB")

    def _on_ready(self, script) -> None:
        self._show_status("Kuruluyor; uygulama yeniden açılacak…")
        try:
            updater.launch_installer(script)
        except OSError as e:
            self._on_failed(f"Kurulum başlatılamadı: {e}")
            return
        self.choice = INSTALLED
        self.accept()
        self._quit_app()

    def _on_failed(self, message: str) -> None:
        self.progress.hide()
        self._set_busy(False)
        self.install_btn.setText("Tekrar dene")
        self._show_status(message or "Güncelleme başarısız.", error=True)

    def _show_status(self, text: str, error: bool = False) -> None:
        self.status.setStyleSheet(f"color: {t.RED};" if error else "")
        self.status.setText(text)
        self.status.show()


__all__ = ["UpdateDialog", "UpdateError", "INSTALLED", "SKIPPED", "LATER", "OPENED_PAGE"]
