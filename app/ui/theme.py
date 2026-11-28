"""Tema: tasarım dosyasındaki (firsat_radar_ui.py) açık tema varsayılan; koyu tema isteğe bağlı.

Renkler modül düzeyindeki adlardır (t.PRIMARY, t.TEXT…); `apply("light"|"dark")` bunları
günceller. Bileşenler renkleri oluşturulurken okuduğu için tema değişince ana pencere yeniden
kurulur (bkz. MainWindow.set_theme).
"""

from __future__ import annotations

PALETTES: dict[str, dict[str, str]] = {
    # Kullanıcının tasarımı (firsat_radar_ui.py)
    "light": dict(
        BG="#F5F7FC", SIDEBAR="#FFFFFF", SURFACE="#FFFFFF", SURFACE_2="#F0F4FC", BORDER="#E8EDF6",
        INPUT_BORDER="#E1E7F1", TEXT="#18243A", TITLE="#17243B", TEXT_MUTED="#7D8AA3", NAV_TEXT="#65738C",
        PRIMARY="#2864F0", PRIMARY_TEXT="#245BEE", PRIMARY_SOFT="#EAF0FF", PRIMARY_HOVER="#E5EDFF",
        BUTTON_TEXT="#33435F", HEADER_BG="#F7F9FD", HEADER_TEXT="#6B7890", GRID="#F0F2F7", ROW_ALT="#FAFBFE",
        PROGRESS_BG="#EAF0F8", ICON_BG="#EEF3FF",
        GREEN="#16845B", GREEN_SOFT="#E8F8F0", BLUE="#2864F0", PURPLE="#6D4AE8", AMBER="#B76E00",
        AMBER_SOFT="#FFF4E0", RED="#D63B3B", RED_SOFT="#FDECEC", GRAY="#7D8AA3",
        GRAD_A="#5546E8", GRAD_B="#2687F5", ON_PRIMARY="#FFFFFF",
    ),
    "dark": dict(
        BG="#0D1426", SIDEBAR="#0A101F", SURFACE="#141D35", SURFACE_2="#1A2544", BORDER="#24314F",
        INPUT_BORDER="#2B3A5E", TEXT="#E6E9F2", TITLE="#F1F4FA", TEXT_MUTED="#8B95B2", NAV_TEXT="#97A2C0",
        PRIMARY="#5B8CFF", PRIMARY_TEXT="#8DB0FF", PRIMARY_SOFT="#1E2C52", PRIMARY_HOVER="#22325C",
        BUTTON_TEXT="#D5DBEA", HEADER_BG="#141D35", HEADER_TEXT="#8B95B2", GRID="#24314F", ROW_ALT="#172142",
        PROGRESS_BG="#22304F", ICON_BG="#1E2C52",
        GREEN="#22C55E", GREEN_SOFT="#123A2A", BLUE="#3B82F6", PURPLE="#8B5CF6", AMBER="#F59E0B",
        AMBER_SOFT="#3A2C10", RED="#EF4444", RED_SOFT="#3F1A1F", GRAY="#64748B",
        GRAD_A="#4B3FD0", GRAD_B="#1F6FD8", ON_PRIMARY="#FFFFFF",
    ),
}

FONT_FAMILY = '"Segoe UI", "Inter", "DejaVu Sans", sans-serif'
CURRENT = "light"

# Modül düzeyi adlar (apply ile doldurulur); tür denetimi ve IDE için ilk değerler açık tema.
BG = SIDEBAR = SURFACE = SURFACE_2 = BORDER = INPUT_BORDER = TEXT = TITLE = TEXT_MUTED = NAV_TEXT = ""
PRIMARY = PRIMARY_TEXT = PRIMARY_SOFT = PRIMARY_HOVER = BUTTON_TEXT = HEADER_BG = HEADER_TEXT = GRID = ""
ROW_ALT = PROGRESS_BG = ICON_BG = GREEN = GREEN_SOFT = BLUE = PURPLE = AMBER = AMBER_SOFT = RED = ""
RED_SOFT = GRAY = GRAD_A = GRAD_B = ON_PRIMARY = ""


def apply(name: str) -> str:
    """Temayı uygular; geçerli tema adını döner."""
    global CURRENT
    CURRENT = name if name in PALETTES else "light"
    globals().update(PALETTES[CURRENT])
    try:  # etiket renk eşlemeleri temaya bağlı
        from app.ui import labels

        labels.refresh_colors()
    except ImportError:
        pass
    return CURRENT


apply("light")


def soft(color: str, alpha: float = 0.14) -> str:
    """Bir rengin yarı saydam hali (rozet arka planları için)."""
    c = color.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def build_stylesheet(icons: dict[str, str]) -> str:
    arrow_up, arrow_down, check = icons["up"], icons["down"], icons["check"]
    return f"""
* {{ font-family: {FONT_FAMILY}; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QWidget#Page, QWidget#Main, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget,
QDialog {{ background: {BG}; }}
QFrame#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
QLabel#Brand {{ color: {PRIMARY_TEXT}; font-size: 15pt; font-weight: 800; }}
QLabel#BrandSub {{ color: {TEXT_MUTED}; font-size: 9pt; }}
QLabel#PageTitle {{ font-size: 19pt; font-weight: 700; color: {TITLE}; }}
QLabel#PageSubtitle, QLabel#Muted {{ color: {TEXT_MUTED}; }}
QLabel#SectionTitle {{ font-size: 11pt; font-weight: 650; color: {TITLE}; }}
QLabel#Metric {{ font-size: 20pt; font-weight: 700; color: {TITLE}; }}
QLabel#CardTitle {{ font-weight: 600; color: {TITLE}; }}
QFrame#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#Card QLabel, QFrame#Card QCheckBox {{ background: transparent; }}
QFrame#Row {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#Row:hover {{ border-color: {PRIMARY}; }}
QFrame#Row QLabel {{ background: transparent; }}
QLabel#Badge {{ border-radius: 8px; padding: 3px 9px; font-size: 8.5pt; font-weight: 600; }}
QLabel#Notice {{ background: {AMBER_SOFT}; border: 1px solid {BORDER}; border-radius: 10px; padding: 9px 12px;
                 color: {TEXT}; }}
QPushButton {{ border: 0; border-radius: 9px; padding: 9px 13px; background: {SURFACE_2}; color: {BUTTON_TEXT};
               font-weight: 600; }}
QPushButton:hover {{ background: {PRIMARY_HOVER}; color: {PRIMARY_TEXT}; }}
QPushButton:disabled {{ color: {TEXT_MUTED}; }}
QPushButton#Primary {{ background: {PRIMARY}; color: {ON_PRIMARY}; }}
QPushButton#Primary:hover {{ background: {PRIMARY_TEXT}; color: {ON_PRIMARY}; }}
QPushButton#Danger {{ color: {RED}; }}
QPushButton#Nav {{ text-align: left; padding: 11px 12px; background: transparent; color: {NAV_TEXT};
                   font-weight: 600; }}
QPushButton#Nav:hover {{ background: {SURFACE_2}; color: {PRIMARY_TEXT}; }}
QPushButton#Nav:checked {{ background: {PRIMARY_SOFT}; color: {PRIMARY_TEXT}; }}
QPushButton#IconButton {{ padding: 8px 12px; font-size: 11pt; }}
QPushButton#Link {{ background: transparent; color: {PRIMARY_TEXT}; padding: 4px 0; text-align: left; }}
QToolButton {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 3px 7px;
               color: {TEXT_MUTED}; }}
QToolButton:hover {{ border-color: {PRIMARY}; color: {PRIMARY_TEXT}; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit, QTextEdit, QPlainTextEdit {{
    background: {SURFACE}; border: 1px solid {INPUT_BORDER}; border-radius: 9px; padding: 8px 10px;
    selection-background-color: {PRIMARY}; selection-color: {ON_PRIMARY}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateTimeEdit:focus, QTextEdit:focus,
QPlainTextEdit:focus {{ border-color: {PRIMARY}; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER};
    selection-background-color: {PRIMARY_SOFT}; selection-color: {PRIMARY_TEXT}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({arrow_down}); width: 10px; height: 10px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QDateTimeEdit::up-button, QDateTimeEdit::down-button {{ background: transparent; border: none; width: 18px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateTimeEdit::up-arrow {{ image: url({arrow_up}); width: 8px; height: 8px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateTimeEdit::down-arrow {{ image: url({arrow_down}); width: 8px;
    height: 8px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {INPUT_BORDER};
                        background: {SURFACE}; }}
QCheckBox::indicator:checked {{ background: {PRIMARY}; border-color: {PRIMARY}; image: url({check}); }}
QProgressBar {{ border: 0; background: {PROGRESS_BG}; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 4px; }}
QTableView, QTableWidget {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px;
    gridline-color: {GRID}; alternate-background-color: {ROW_ALT}; selection-background-color: {PRIMARY_SOFT};
    selection-color: {TEXT}; }}
QHeaderView::section {{ background: {HEADER_BG}; color: {HEADER_TEXT}; border: 0; border-bottom: 1px solid {BORDER};
                        padding: 9px; font-weight: 700; text-align: left; }}
QTableView::item {{ padding: 4px 8px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 7px; border-radius: 8px; }}
QListWidget::item:selected {{ background: {PRIMARY_SOFT}; color: {TEXT}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {TEXT_MUTED}; padding: 9px 14px; border-bottom: 2px solid transparent;
                font-weight: 600; }}
QTabBar::tab:selected {{ color: {PRIMARY_TEXT}; border-bottom-color: {PRIMARY}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {BORDER}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QToolTip {{ background: {SURFACE}; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px; }}
QSplitter::handle {{ background: transparent; }}
QStatusBar {{ color: {TEXT_MUTED}; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; }}
QMenu::item:selected {{ background: {PRIMARY_SOFT}; }}
"""
