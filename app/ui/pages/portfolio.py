"""Profil ve proje portföyü düzenleme ekranı (Aşama 3)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QSpinBox, QDoubleSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from app.database.models import SkillLevel
from app.portfolio.profile_manager import SCOPE_CHOICES, ProfileData, ProfileManager, SkillData
from app.portfolio.project_manager import (
    COMMERCIALIZATION_CHOICES, IP_CHOICES, STAGE_CHOICES, ProjectData, ProjectManager,
)
from app.portfolio.validation import ValidationError
from app.ui import labels as L
from app.ui import theme as t
from app.ui.components.widgets import Card, page_header, scroll_page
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
    def __init__(self, manager: ProfileManager) -> None:
        super().__init__()
        self.pm = manager
        content = QWidget()
        content.setObjectName("Page")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(12)

        self.f: dict[str, QWidget] = {
            "full_name": QLineEdit(), "email": QLineEdit(),
            "university": QLineEdit(), "faculty": QLineEdit(), "department": QLineEdit(),
            "grade": QSpinBox(), "country": QLineEdit(), "city": QLineEdit(),
            "english_level": _editable_combo(ENGLISH_LEVELS[1:], "ör. B2"),
            "citizenship": QLineEdit(),
            "scope_preference": QComboBox(),
            "career_goals": _multiline(90, "Kısa ve orta vadeli kariyer hedeflerin…"),
        }
        self.f["grade"].setRange(0, 8)
        self.f["grade"].setSpecialValueText("Hazırlık")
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
        bar.addWidget(self.status, 1)
        bar.addStretch(1)
        bar.addWidget(save)
        lay.addLayout(bar)
        lay.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll_page(content))

    def load(self) -> None:
        p = self.pm.load().profile
        for key, w in self.f.items():
            v = getattr(p, key)
            if key == "grade":
                w.setValue(v or 0)
            elif key == "scope_preference":
                w.setCurrentIndex(max(0, w.findData(v)))
            else:
                _set_text(w, v)
        self.status.hide()

    def collect(self) -> ProfileData:
        return ProfileData(
            **{k: _text(w) for k, w in self.f.items() if k not in ("grade", "scope_preference")},
            grade=self.f["grade"].value(),
            scope_preference=self.f["scope_preference"].currentData(),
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
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(14)

        skills = Card("Teknik yetkinlikler")
        hint = QLabel("Seviyeler eşleştirme puanını etkiler. Kanıt bağlantısı eklemek, ilanlardaki "
                      "şartlarla karşılaştırmayı güçlendirir.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        skills.body.addWidget(hint)
        self.table = make_table(["Beceri", "Seviye", "Kanıt", "Son güncelleme"])
        self.table.doubleClicked.connect(lambda _: self.edit_skill())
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


class ProjectsTab(QWidget):
    def __init__(self, manager: ProjectManager) -> None:
        super().__init__()
        self.pm = manager
        self.projects: list[ProjectData] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = Card("Projeler")
        self.list = QListWidget()
        self.list.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; }}"
            f"QListWidget::item {{ padding: 8px; border-radius: 6px; }}"
            f"QListWidget::item:selected {{ background: {t.SURFACE_2}; border-left: 3px solid {t.PURPLE}; }}")
        self.list.currentRowChanged.connect(self._on_select)
        left.body.addWidget(self.list, 1)
        new = _primary("Yeni proje")
        new.clicked.connect(self.new_project)
        left.body.addWidget(new)
        left.setMinimumWidth(240)
        splitter.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.missing = QLabel()
        self.missing.setObjectName("Notice")
        self.missing.setWordWrap(True)
        rl.addWidget(self.missing)
        self.editor = ProjectEditor()
        rl.addWidget(self.editor, 1)
        bar = QHBoxLayout()
        self.status = _status_label()
        self.delete_btn = _danger("Projeyi sil")
        self.delete_btn.clicked.connect(self.delete_project)
        save = _primary("Kaydet")
        save.clicked.connect(self.save)
        bar.addWidget(self.status, 1)
        bar.addStretch(1)
        bar.addWidget(self.delete_btn)
        bar.addWidget(save)
        rl.addLayout(bar)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        lay.addWidget(splitter, 1)
        self._ignore_select = False

    def load(self, select_id: int | None = None) -> None:
        current = select_id if select_id is not None else self.editor.project_id
        self.projects = self.pm.list()
        self._ignore_select = True
        self.list.clear()
        target = 0
        for i, p in enumerate(self.projects):
            missing = len(p.missing_fields())
            item = QListWidgetItem(p.name + (f"\n{missing} eksik alan" if missing else "\nBilgiler tam"))
            item.setData(Qt.ItemDataRole.UserRole, p.id)
            self.list.addItem(item)
            if p.id == current:
                target = i
        self._ignore_select = False
        if self.projects:
            self.list.setCurrentRow(target)
            self._on_select(target, force=True)
        else:
            self.new_project()

    def _confirm_discard(self) -> bool:
        if not self.editor.is_dirty():
            return True
        return QMessageBox.question(self, "Kaydedilmemiş değişiklikler",
                                    "Bu projede kaydedilmemiş değişiklikler var. Vazgeçilsin mi?") \
            == QMessageBox.StandardButton.Yes

    def _on_select(self, row: int, force: bool = False) -> None:
        if self._ignore_select or row < 0 or row >= len(self.projects):
            return
        p = self.projects[row]
        if not force and p.id == self.editor.project_id:
            return
        if not force and not self._confirm_discard():
            self._ignore_select = True
            prev = next((i for i, x in enumerate(self.projects) if x.id == self.editor.project_id), -1)
            self.list.setCurrentRow(prev)
            self._ignore_select = False
            return
        self.editor.load(p)
        self._update_missing(p)
        self.delete_btn.setEnabled(True)
        self.status.hide()

    def _update_missing(self, p: ProjectData) -> None:
        missing = p.missing_fields()
        self.missing.setText("Eşleştirmeyi güçlendirmek için doldurulması önerilen alanlar: " + ", ".join(missing)
                             if missing else "")
        self.missing.setVisible(bool(missing))

    def new_project(self) -> None:
        if self.editor.project_id is not None and not self._confirm_discard():
            return
        self._ignore_select = True
        self.list.clearSelection()
        self.list.setCurrentRow(-1)
        self._ignore_select = False
        self.editor.load(None)
        self.missing.hide()
        self.delete_btn.setEnabled(False)
        self.status.hide()

    def save(self) -> None:
        try:
            pid = self.pm.save(self.editor.collect())
        except ValidationError as e:
            _show_status(self.status, e.message, ok=False)
            if e.field in self.editor.f:
                self.editor.f[e.field].setFocus()
            return
        self.editor.project_id = pid
        self.editor.mark_clean()
        self.load(select_id=pid)
        _show_status(self.status, "Proje kaydedildi.", ok=True)

    def delete_project(self) -> None:
        pid = self.editor.project_id
        if pid is None:
            return
        name = self.editor.collect().name
        if QMessageBox.question(self, "Projeyi sil", f"“{name}” projesi kalıcı olarak silinsin mi?") \
                != QMessageBox.StandardButton.Yes:
            return
        self.pm.delete(pid)
        self.editor.project_id = None
        self.editor.mark_clean()
        self.load()


# --------------------------------------------------------------------------- #


class PortfolioPage(QWidget):
    def __init__(self, data: UIData) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.data = data
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(8)
        lay.addWidget(page_header("Profil ve projelerim",
                                  "Fırsat eşleştirmesinde kullanılan bilgiler. Ne kadar eksiksiz olursa "
                                  "uygunluk puanları o kadar isabetli olur."))
        self.tabs = QTabWidget()
        self.profile_tab = ProfileTab(ProfileManager(data.db))
        self.skills_tab = SkillsTab(ProfileManager(data.db))
        self.projects_tab = ProjectsTab(ProjectManager(data.db))
        self.tabs.addTab(self.profile_tab, "Profil")
        self.tabs.addTab(self.skills_tab, "Beceriler ve ilgi alanları")
        self.tabs.addTab(self.projects_tab, "Projeler")
        self.tabs.currentChanged.connect(lambda _: self._load_current())
        lay.addWidget(self.tabs, 1)

    def _load_current(self) -> None:
        w = self.tabs.currentWidget()
        if w is self.projects_tab and self.projects_tab.editor.is_dirty():
            return  # düzenlemeyi ezme
        w.load()

    def refresh(self) -> None:
        self._load_current()
