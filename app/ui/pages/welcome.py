"""İlk açılış penceresi: profil boşsa kullanıcıyı profilini oluşturmaya davet eder; eski sürümlerin
herkese yüklediği örnek profil bulunursa onu silme ya da sahiplenme seçeneği sunar."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.portfolio.profile_manager import ProfileManager, ProfileStatus
from app.ui import theme as t
from app.ui.components.widgets import PastelBlock, StarBadge, TextLabel

# Pencerenin sonucu: ana pencere buna göre profil sayfasını açar.
CREATE_PROFILE = "create_profile"
KEEP = "keep"
LATER = "later"


class WelcomeDialog(QDialog):
    def __init__(self, manager: ProfileManager, status: ProfileStatus, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pm = manager
        self.status = status
        self.choice = LATER
        self.setWindowTitle("FırsatRadar AI")
        self.setModal(True)
        self.setMinimumWidth(560)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        block = PastelBlock(t.PINK if status == ProfileStatus.LEGACY_EXAMPLE else t.BUTTER, radius=28, margins=26)
        outer.addWidget(block)

        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(StarBadge("!" if status == ProfileStatus.LEGACY_EXAMPLE else "Hoş\ngeldin", "#FFFFFF", 78,
                                 rotation=-10, font_pt=9.5))
        title = QLabel("Bu profil sana ait mi?" if status == ProfileStatus.LEGACY_EXAMPLE
                       else "Önce <i>seni</i> tanıyalım")
        title.setTextFormat(Qt.TextFormat.RichText)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 22pt; font-weight: 500;")
        head.addWidget(title, 1)
        block.body.addLayout(head)

        if status == ProfileStatus.LEGACY_EXAMPLE:
            p = manager.load().profile
            text = ("Uygulamanın eski bir sürümü, ilk açılışta geliştiricinin örnek profilini yükledi"
                    f" ({p.university or 'üniversite yok'} · {p.department or 'bölüm yok'}). "
                    "Öneriler bu profile göre puanlanıyor.\n\n"
                    "Kendi profilini oluşturmak için örnek profili sil. İlanlar, başvurular ve ayarlar korunur.")
        else:
            text = ("Fırsatları sana göre puanlayabilmem için bölümünü, becerilerini, ilgi alanlarını ve "
                    "projelerini bilmem gerekiyor. Bilgilerin yalnızca bu bilgisayarda saklanır.\n\n"
                    "Profilini doldurana kadar fırsatları görebilirsin, ama kişisel uygunluk puanı hesaplanmaz.")
        body = TextLabel(text)
        body.setWordWrap(True)
        block.body.addWidget(body)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        if status == ProfileStatus.LEGACY_EXAMPLE:
            keep = QPushButton("Bu profil bana ait")
            keep.clicked.connect(self._keep)
            wipe = QPushButton("Örnek profili sil")
            wipe.setObjectName("Primary")
            wipe.clicked.connect(self._wipe)
            buttons.addWidget(keep)
            buttons.addWidget(wipe)
            wipe.setDefault(True)
        else:
            later = QPushButton("Daha sonra")
            later.clicked.connect(self.reject)
            create = QPushButton("Profilimi oluştur →")
            create.setObjectName("Primary")
            create.clicked.connect(self._create)
            buttons.addWidget(later)
            buttons.addWidget(create)
            create.setDefault(True)
        block.body.addSpacing(6)
        block.body.addLayout(buttons)

    def _keep(self) -> None:
        self.pm.mark_setup_done()
        self.choice = KEEP
        self.accept()

    def _wipe(self) -> None:
        self.pm.reset()
        self.choice = CREATE_PROFILE
        self.accept()

    def _create(self) -> None:
        self.choice = CREATE_PROFILE
        self.accept()
