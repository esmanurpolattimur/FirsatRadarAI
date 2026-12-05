"""Profil ve proje portföyü düzenleme ekranı (Aşama 3)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QSpinBox, QDoubleSpinBox, QVBoxLayout, QWidget,
)

from app.database.models import SkillLevel
from app.portfolio.profile_manager import EDUCATION_LEVELS, SCOPE_CHOICES, ProfileData, ProfileManager, SkillData
from app.portfolio.project_manager import (
    COMMERCIALIZATION_CHOICES, IP_CHOICES, STAGE_CHOICES, ProjectData, ProjectManager,
)
from app.portfolio.validation import ValidationError
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import (
    Badge, Card, EmptyState, LinkLabel, ScrollPage, TextLabel, clear_layout, page_header, scroll_page,
)
from app.ui.data import UIData
from app.ui.pages.tables import fill_table, make_table

ENGLISH_LEVELS = ["", "A1", "A2", "B1", "B2", "C1", "C2", "Ana dil"]


def _primary(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("Primary")
    return b


def _danger(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setStyleSheet(f"QPushButton {{ color: {t.RED}; }} QPushButton:hover {{ border-color: {t.RED}; }}")
    return b


def _status_label() -> QLabel:
    lbl = QLabel()
    lbl.setWordWrap(True)
    lbl.hide()
    return lbl


def _show_status(lbl: QLabel, text: str, ok: bool) -> None:
    lbl.setText(text)
    lbl.setStyleSheet(f"color: {t.GREEN if ok else t.RED};")
    lbl.show()


def _editable_combo(choices: list[str], placeholder: str = "") -> QComboBox:
    cb = QComboBox()
    cb.setEditable(True)
    cb.addItems([""] + choices)
    cb.lineEdit().setPlaceholderText(placeholder)
    return cb


def _text(widget) -> str:
    if isinstance(widget, QPlainTextEdit):
        return widget.toPlainText()
    if isinstance(widget, QComboBox):
        return widget.currentText()
    return widget.text()


def _set_text(widget, value) -> None:
    value = "" if value is None else value
    if isinstance(widget, QPlainTextEdit):
        widget.setPlainText(value)
    elif isinstance(widget, QComboBox):
        widget.setCurrentText(value)
    else:
        widget.setText(value)


def _multiline(height: int = 70, placeholder: str = "") -> QPlainTextEdit:
    w = QPlainTextEdit()
    w.setFixedHeight(height)
    w.setPlaceholderText(placeholder)
    return w


# --------------------------------------------------------------------------- #
# Profil
# --------------------------------------------------------------------------- #


class ProfileTab(QWidget):
    profile_reset = Signal()

    def __init__(self, manager: ProfileManager) -> None:
        super().__init__()
        self.pm = manager
        content = QWidget()
        content.setObjectName("Page")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self.f: dict[str, QWidget] = {
            "full_name": QLineEdit(), "email": QLineEdit(),
            "university": QLineEdit(), "faculty": QLineEdit(), "department": QLineEdit(),
            "grade": QSpinBox(), "education_level": QComboBox(), "country": QLineEdit(), "city": QLineEdit(),
            "english_level": _editable_combo(ENGLISH_LEVELS[1:], "ör. B2"),
            "citizenship": QLineEdit(),
            "scope_preference": QComboBox(),
            "career_goals": _multiline(90, "Kısa ve orta vadeli kariyer hedeflerin…"),
        }
        self.f["grade"].setRange(0, 8)
        self.f["grade"].setSpecialValueText("Hazırlık")
        self.f["education_level"].addItem("Seçilmedi", None)
        for key, label in EDUCATION_LEVELS.items():
            self.f["education_level"].addItem(label, key)
        self.f["education_level"].setToolTip("İlanların hedef kitlesi (lise, lisans, lisansüstü…) buna göre "
                                             "değerlendirilir.")
        for key, label in SCOPE_CHOICES.items():
            self.f["scope_preference"].addItem(label, key)
        self.f["citizenship"].setPlaceholderText("Vatandaşlık şartı olan ilanlar için")

        personal = Card("Kişisel bilgiler")
        pf = QFormLayout()
        pf.addRow("Ad soyad", self.f["full_name"])
        pf.addRow("E-posta", self.f["email"])
        pf.addRow("Vatandaşlık", self.f["citizenship"])
        pf.addRow("İngilizce seviyesi", self.f["english_level"])
        personal.body.addLayout(pf)

        academic = Card("Akademik bilgiler")
        af = QFormLayout()
        af.addRow("Üniversite", self.f["university"])
        af.addRow("Fakülte", self.f["faculty"])
        af.addRow("Bölüm *", self.f["department"])
        af.addRow("Öğrenim seviyesi", self.f["education_level"])
        af.addRow("Sınıf", self.f["grade"])
        academic.body.addLayout(af)

        prefs = Card("Konum ve hedefler")
        gf = QFormLayout()
        gf.addRow("Ülke", self.f["country"])
        gf.addRow("Şehir", self.f["city"])
        gf.addRow("Fırsat kapsamı", self.f["scope_preference"])
        gf.addRow("Kariyer hedefleri", self.f["career_goals"])
        prefs.body.addLayout(gf)

        grid = QGridLayout()
        grid.setSpacing(14)
        grid.addWidget(academic, 0, 0)
        grid.addWidget(personal, 0, 1)
        grid.addWidget(prefs, 1, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)

        bar = QHBoxLayout()
        self.status = _status_label()
        save = _primary("Profili kaydet")
        save.clicked.connect(self.save)
        reset = _danger("Profili sıfırla")
        reset.setToolTip("Profil bilgilerini, becerileri, ilgi alanlarını ve projeleri siler. "
                         "İlanlar, başvurular ve ayarlar korunur.")
        reset.clicked.connect(lambda: self.reset())
        bar.addWidget(self.status, 1)
        bar.addStretch(1)
        bar.addWidget(reset)
        bar.addWidget(save)
        lay.addLayout(bar)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(content)

    def load(self) -> None:
        p = self.pm.load().profile
        for key, w in self.f.items():
            v = getattr(p, key)
            if key == "grade":
                w.setValue(v or 0)
            elif key in ("scope_preference", "education_level"):
                w.setCurrentIndex(max(0, w.findData(v)))
            else:
                _set_text(w, v)
        self.status.hide()

    def collect(self) -> ProfileData:
        return ProfileData(
            **{k: _text(w) for k, w in self.f.items() if k not in ("grade", "scope_preference", "education_level")},
            grade=self.f["grade"].value(),
            scope_preference=self.f["scope_preference"].currentData(),
            education_level=self.f["education_level"].currentData(),
        )

    def save(self) -> None:
        try:
            self.pm.save_profile(self.collect())
        except ValidationError as e:
            _show_status(self.status, e.message, ok=False)
            if e.field in self.f:
                self.f[e.field].setFocus()
            return
        _show_status(self.status, "Profil kaydedildi.", ok=True)

    def reset(self, confirm: bool = True) -> bool:
        if confirm:
            from PySide6.QtWidgets import QMessageBox

            answer = QMessageBox.question(
                self, "Profili sıfırla",
                "Profil bilgilerin, becerilerin, ilgi alanların ve projelerin silinecek. "
                "İlanlar, başvurular ve ayarlar korunur.\n\nDevam edilsin mi?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return False
        self.pm.reset()
        self.load()
        _show_status(self.status, "Profil sıfırlandı. Kendi bilgilerini girip kaydedebilirsin.", ok=True)
        self.profile_reset.emit()
        return True


# --------------------------------------------------------------------------- #
# Beceriler ve ilgi alanları
# --------------------------------------------------------------------------- #


class SkillDialog(QDialog):
    def __init__(self, skill: SkillData | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Beceriyi düzenle" if skill else "Beceri ekle")
        self.setMinimumWidth(420)
        self.skill_id = skill.id if skill else None
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(skill.name if skill else "")
        self.level = QComboBox()
        for lvl in SkillLevel:
            self.level.addItem(L.SKILL_LEVEL[lvl], lvl)
        self.level.setCurrentIndex(self.level.findData(skill.level if skill else SkillLevel.INTERMEDIATE))
        self.evidence = QLineEdit(skill.evidence_url or "" if skill else "")
        self.evidence.setPlaceholderText("İsteğe bağlı: proje, sertifika veya GitHub bağlantısı")
        form.addRow("Beceri *", self.name)
        form.addRow("Seviye", self.level)
        form.addRow("Kanıt bağlantısı", self.evidence)
        lay.addLayout(form)
        self.status = _status_label()
        lay.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Kaydet")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgeç")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def data(self) -> SkillData:
        return SkillData(self.skill_id, self.name.text(), self.level.currentData(), self.evidence.text())


class SkillsTab(QWidget):
    def __init__(self, manager: ProfileManager) -> None:
        super().__init__()
        self.pm = manager
        self.skills: list[SkillData] = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        skills = Card("Teknik yetkinlikler")
        hint = QLabel("Seviyeler eşleştirme puanını etkiler. Kanıt bağlantısı eklemek, ilanlardaki "
                      "şartlarla karşılaştırmayı güçlendirir.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        skills.body.addWidget(hint)
        self.table = make_table(["Beceri", "Seviye", "Kanıt", "Son güncelleme"])
        self.table.doubleClicked.connect(lambda _: self.edit_skill())
        self.table.setMinimumHeight(260)
        skills.body.addWidget(self.table, 1)
        row = QHBoxLayout()
        add = _primary("Beceri ekle")
        add.clicked.connect(lambda: self.edit_skill(new=True))
        edit = QPushButton("Düzenle")
        edit.clicked.connect(lambda: self.edit_skill())
        delete = _danger("Sil")
        delete.clicked.connect(self.delete_skill)
        row.addWidget(add)
        row.addWidget(edit)
        row.addStretch(1)
        row.addWidget(delete)
        skills.body.addLayout(row)
        lay.addWidget(skills, 3)

        interests = Card("İlgi alanları")
        ihint = QLabel("Önem katsayısı (0,5–3) bu alandaki fırsatların sıralamadaki ağırlığını belirler.")
        ihint.setObjectName("Muted")
        ihint.setWordWrap(True)
        interests.body.addWidget(ihint)
        self.interest_list = QListWidget()
        self.interest_list.setStyleSheet(
            f"QListWidget {{ background: {t.SURFACE_2}; border: 1px solid {t.BORDER}; border-radius: 6px; }}"
            "QListWidget::item { padding: 6px; }")
        interests.body.addWidget(self.interest_list, 1)
        add_row = QHBoxLayout()
        self.interest_name = QLineEdit()
        self.interest_name.setPlaceholderText("Yeni ilgi alanı")
        self.interest_name.returnPressed.connect(self.add_interest)
        self.interest_weight = QDoubleSpinBox()
        self.interest_weight.setRange(0.5, 3.0)
        self.interest_weight.setSingleStep(0.5)
        self.interest_weight.setValue(1.0)
        self.interest_weight.setToolTip("Önem katsayısı")
        add_i = _primary("Ekle")
        add_i.clicked.connect(self.add_interest)
        add_row.addWidget(self.interest_name, 1)
        add_row.addWidget(self.interest_weight)
        add_row.addWidget(add_i)
        interests.body.addLayout(add_row)
        del_i = _danger("Seçileni sil")
        del_i.clicked.connect(self.delete_interest)
        interests.body.addWidget(del_i, alignment=Qt.AlignmentFlag.AlignRight)
        self.interest_status = _status_label()
        interests.body.addWidget(self.interest_status)
        lay.addWidget(interests, 2)

    def load(self) -> None:
        full = self.pm.load()
        self.skills = full.skills
        fill_table(self.table, [[s.name, L.SKILL_LEVEL[s.level], s.evidence_url or "—",
                                 L.fmt_date(s.updated_at.date()) if s.updated_at else "—"] for s in self.skills])
        self.interest_list.clear()
        for i in full.interests:
            label = i.name if i.weight == 1.0 else f"{i.name}  (×{i.weight:g})"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, i.id)
            self.interest_list.addItem(item)

    def _selected_skill(self) -> SkillData | None:
        rows = self.table.selectionModel().selectedRows()
        return self.skills[rows[0].row()] if rows else None

    def edit_skill(self, new: bool = False) -> None:
        skill = None if new else self._selected_skill()
        if not new and skill is None:
            return
        dlg = SkillDialog(skill, self)
        while dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.pm.save_skill(dlg.data())
                break
            except ValidationError as e:
                _show_status(dlg.status, e.message, ok=False)
        self.load()

    def delete_skill(self) -> None:
        skill = self._selected_skill()
        if skill and QMessageBox.question(self, "Beceriyi sil", f"“{skill.name}” silinsin mi?") \
                == QMessageBox.StandardButton.Yes:
            self.pm.delete_skill(skill.id)
            self.load()

    def add_interest(self) -> None:
        try:
            self.pm.add_interest(self.interest_name.text(), self.interest_weight.value())
        except ValidationError as e:
            _show_status(self.interest_status, e.message, ok=False)
            return
        self.interest_name.clear()
        self.interest_weight.setValue(1.0)
        self.interest_status.hide()
        self.load()

    def delete_interest(self) -> None:
        item = self.interest_list.currentItem()
        if item is not None:
            self.pm.delete_interest(item.data(Qt.ItemDataRole.UserRole))
            self.load()


# --------------------------------------------------------------------------- #
# Projeler
# --------------------------------------------------------------------------- #


class ProjectEditor(QWidget):
    """Seçili projenin bütün alanları (bölüm 9)."""

    def __init__(self) -> None:
        super().__init__()
        self.project_id: int | None = None
        self._loaded: ProjectData | None = None
        content = QWidget()
        content.setObjectName("Page")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(12)

        self.f: dict[str, QWidget] = {
            "name": QLineEdit(),
            "description": _multiline(70, "Projenin kısa özeti"),
            "problem": _multiline(70, "Hangi problemi çözüyor?"),
            "solution": _multiline(70, "Nasıl çözüyor?"),
            "technologies": QLineEdit(),
            "domains": QLineEdit(),
            "stage": _editable_combo(STAGE_CHOICES, "Proje aşaması"),
            "target_sector": QLineEdit(),
            "commercialization_stage": _editable_combo(COMMERCIALIZATION_CHOICES, "Ticarileşme potansiyeli"),
            "ip_status": _editable_combo(IP_CHOICES, "Patent / fikrî mülkiyet durumu"),
            "team_members": QLineEdit(),
            "advisor": QLineEdit(),
            "github_url": QLineEdit(),
            "demo_url": QLineEdit(),
            "presentation_path": QLineEdit(),
        }
        self.f["technologies"].setPlaceholderText("Virgülle ayırın: Python, PyTorch, YOLO")
        self.f["domains"].setPlaceholderText("Virgülle ayırın: Bilgisayarlı görü, Tarım teknolojileri")
        self.f["team_members"].setPlaceholderText("Virgülle ayırın")
        self.f["github_url"].setPlaceholderText("https://github.com/…")
        self.f["demo_url"].setPlaceholderText("https://…")

        about = Card("Proje")
        f1 = QFormLayout()
        f1.addRow("Proje adı *", self.f["name"])
        f1.addRow("Açıklama", self.f["description"])
        f1.addRow("Problem", self.f["problem"])
        f1.addRow("Çözüm", self.f["solution"])
        about.body.addLayout(f1)
        lay.addWidget(about)

        match = Card("Eşleştirme bilgileri")
        f2 = QFormLayout()
        f2.addRow("Teknolojiler", self.f["technologies"])
        f2.addRow("İlgili alanlar", self.f["domains"])
        f2.addRow("Hedef sektör", self.f["target_sector"])
        f2.addRow("Aşama", self.f["stage"])
        f2.addRow("Ticarileşme", self.f["commercialization_stage"])
        f2.addRow("Fikrî mülkiyet", self.f["ip_status"])
        match.body.addLayout(f2)
        lay.addWidget(match)

        team = Card("Takım ve bağlantılar")
        f3 = QFormLayout()
        f3.addRow("Takım üyeleri", self.f["team_members"])
        f3.addRow("Danışman", self.f["advisor"])
        f3.addRow("GitHub", self.f["github_url"])
        f3.addRow("Demo", self.f["demo_url"])
        pres = QHBoxLayout()
        pres.addWidget(self.f["presentation_path"], 1)
        browse = QPushButton("Seç…")
        browse.clicked.connect(self._pick_presentation)
        pres.addWidget(browse)
        f3.addRow("Sunum dosyası", pres)
        team.body.addLayout(f3)
        lay.addWidget(team)
        lay.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll_page(content))

    def _pick_presentation(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Sunum dosyası seç", "",
                                              "Sunum ve belgeler (*.pptx *.ppt *.pdf *.key *.odp);;Tüm dosyalar (*)")
        if path:
            self.f["presentation_path"].setText(path)

    def load(self, p: ProjectData | None) -> None:
        p = p or ProjectData()
        self.project_id = p.id
        for key, w in self.f.items():
            v = getattr(p, key)
            _set_text(w, ", ".join(v) if isinstance(v, list) else v)
        self._loaded = self.collect()
        self.f["name"].setFocus()

    def collect(self) -> ProjectData:
        return ProjectData(id=self.project_id, **{k: _text(w) for k, w in self.f.items()})

    def is_dirty(self) -> bool:
        return self._loaded is not None and self.collect() != self._loaded

    def mark_clean(self) -> None:
        self._loaded = self.collect()


class ProjectDialog(QDialog):
    """Bir projeyi düzenleme / yeni proje ekleme penceresi (tasarımdaki “Düzenle” düğmesi)."""

    def __init__(self, manager: ProjectManager, project: ProjectData | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pm = manager
        self.saved_id: int | None = None
        self.deleted = False
        self.setWindowTitle(f"Projeyi düzenle: {project.name}" if project else "Yeni proje")
        self.resize(760, 720)
        lay = QVBoxLayout(self)
        self.missing = QLabel()
        self.missing.setObjectName("Notice")
        self.missing.setWordWrap(True)
        lay.addWidget(self.missing)
        self.editor = ProjectEditor()
        self.editor.load(project)
        lay.addWidget(self.editor, 1)
        miss = project.missing_fields() if project else []
        self.missing.setText("Eşleştirmeyi güçlendirmek için doldurulması önerilen alanlar: " + ", ".join(miss))
        self.missing.setVisible(bool(miss))
        bar = QHBoxLayout()
        self.status = _status_label()
        self.delete_btn = _danger("Projeyi sil")
        self.delete_btn.setEnabled(project is not None)
        self.delete_btn.clicked.connect(self.delete_project)
        cancel = QPushButton("Vazgeç")
        cancel.clicked.connect(self.reject)
        save = _primary("Kaydet")
        save.clicked.connect(self.save)
        bar.addWidget(self.status, 1)
        bar.addWidget(self.delete_btn)
        bar.addWidget(cancel)
        bar.addWidget(save)
        lay.addLayout(bar)

    def save(self) -> None:
        try:
            self.saved_id = self.pm.save(self.editor.collect())
        except ValidationError as e:
            _show_status(self.status, e.message, ok=False)
            if e.field in self.editor.f:
                self.editor.f[e.field].setFocus()
            return
        self.editor.mark_clean()
        self.accept()

    def delete_project(self) -> None:
        pid = self.editor.project_id
        if pid is None:
            return
        if QMessageBox.question(self, "Projeyi sil", f"“{self.editor.f['name'].text()}” silinsin mi?") \
                == QMessageBox.StandardButton.Yes:
            self.pm.delete(pid)
            self.deleted = True
            self.accept()

    def reject(self) -> None:
        if self.editor.is_dirty() and QMessageBox.question(
                self, "Kaydedilmemiş değişiklikler", "Kaydedilmemiş değişiklikler var. Vazgeçilsin mi?") \
                != QMessageBox.StandardButton.Yes:
            return
        super().reject()


class ProjectCard(Card):
    def __init__(self, p: ProjectData, on_edit) -> None:
        super().__init__()
        h = QHBoxLayout()
        h.setSpacing(14)
        icon = QLabel("▣")
        icon.setFixedSize(42, 42)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background: {t.ICON_BG}; color: {t.PRIMARY_TEXT}; border-radius: 10px; font-size: 15pt;")
        h.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)
        z = QVBoxLayout()
        z.setSpacing(3)
        name = TextLabel(p.name)
        name.setObjectName("CardTitle")
        z.addWidget(name)
        desc = TextLabel(p.description or "Açıklama eklenmemiş.")
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        z.addWidget(desc)
        tags = " • ".join((p.technologies or [])[:5] + (p.domains or [])[:3])
        if tags:
            tl = TextLabel(tags)
            tl.setObjectName("Muted")
            tl.setWordWrap(True)
            z.addWidget(tl)
        meta = QHBoxLayout()
        if p.stage:
            meta.addWidget(Badge(p.stage, t.PURPLE))
        missing = p.missing_fields()
        meta.addWidget(Badge(f"{len(missing)} eksik alan", t.AMBER) if missing else Badge("Bilgiler tam", t.GREEN))
        if missing:
            meta.itemAt(meta.count() - 1).widget().setToolTip("Eksik: " + ", ".join(missing))
        if p.github_url:
            meta.addWidget(LinkLabel(p.github_url, "GitHub ↗"))
        meta.addStretch(1)
        z.addLayout(meta)
        h.addLayout(z, 1)
        edit = QPushButton("Düzenle")
        edit.clicked.connect(lambda: on_edit(p))
        h.addWidget(edit, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.body.addLayout(h)


class PortfolioPage(ScrollPage):
    """Proje Portföyü (tasarım: firsat_radar_ui.py → portfolio). Profil ve beceriler Ayarlar'da."""

    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.data = data
        self.pm = ProjectManager(data.db)
        self.projects: list[ProjectData] = []
        self.body.addWidget(page_header(
            "Proje Portföyü", "Projelerini fırsatlarla eşleştirerek başvurularında yeniden kullan. Açıklama, "
                              "teknoloji ve alan bilgisi ne kadar eksiksizse eşleştirme o kadar isabetli olur."))
        self.list = QVBoxLayout()
        self.list.setSpacing(12)
        self.body.addLayout(self.list)
        self.new_btn = QPushButton("+ Yeni proje ekle")
        self.new_btn.clicked.connect(lambda: self.edit(None))
        self.body.addWidget(self.new_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.body.addStretch(1)

    def refresh(self) -> None:
        clear_layout(self.list)
        self.projects = self.pm.list()
        if not self.projects:
            card = Card()
            card.body.addWidget(EmptyState("Henüz proje yok",
                                           "Projelerini eklediğinde fırsatlar bu projelerle de eşleştirilir."))
            self.list.addWidget(card)
        for p in self.projects:
            self.list.addWidget(ProjectCard(p, self.edit))

    def dialog(self, project: ProjectData | None) -> ProjectDialog:
        return ProjectDialog(self.pm, project, self)

    def edit(self, project: ProjectData | None) -> None:
        self.dialog(project).exec()
        self.refresh()
