"""Tema: pastel bloklu açık tema varsayılan; koyu tema isteğe bağlı.

Renkler modül düzeyindeki adlardır (t.PRIMARY, t.TEXT…); `apply("light"|"dark")` bunları
günceller. Bileşenler renkleri oluşturulurken okuduğu için tema değişince ana pencere yeniden
kurulur (bkz. MainWindow.set_theme).
"""

from __future__ import annotations

# Pastel tasarım: krem kâğıt zemin, siyah hap menü, kategori başına pastel renk blokları.
# Pastel bloklar her iki temada da aynıdır ve üzerlerindeki yazı her zaman mürekkep rengidir (ON_PASTEL).
_PASTELS = dict(
    BUTTER="#F6DB6A", PINK="#F4A6D2", SAGE="#A9B97C", LAV="#B8BCF2", PEACH="#F9D3AE", CORAL="#F38B80",
    MINT="#A8DCD3", STONE="#E4DFD4", INK="#151515", ON_PASTEL="#151515",
)

PALETTES: dict[str, dict[str, str]] = {
    "light": dict(
        _PASTELS,
        BG="#F7F3EA", SIDEBAR="#151515", SURFACE="#FFFFFF", SURFACE_2="#F1ECE2", BORDER="#E9E3D6",
        INPUT_BORDER="#E2DBCC", TEXT="#151515", TITLE="#151515", TEXT_MUTED="#6D6A75", NAV_TEXT="#A9A6B0",
        NAV_ACTIVE_BG="#FFFFFF", NAV_ACTIVE_TEXT="#151515", NAV_HOVER="#2A2A2D", BRAND="#FFFFFF",
        PRIMARY="#151515", PRIMARY_TEXT="#151515", PRIMARY_SOFT="#E6E7FB", PRIMARY_HOVER="#E8E2D5",
        PRIMARY_PRESSED="#3A3A3D",
        BUTTON_TEXT="#151515", HEADER_BG="#F7F3EA", HEADER_TEXT="#6D6A75", GRID="#F1ECE2", ROW_ALT="#FBF9F4",
        PROGRESS_BG="#EFEAE0", ICON_BG="#E6E7FB",
        GREEN="#2C8A5A", GREEN_SOFT="#DDF1E6", BLUE="#4B57D6", PURPLE="#7A4FD8", AMBER="#B4610A",
        AMBER_SOFT="#FBEBC9", RED="#D2453B", RED_SOFT="#FBE1DE", GRAY="#77747F",
        GRAD_A="#F6DB6A", GRAD_B="#F4A6D2", ON_PRIMARY="#FFFFFF",
    ),
    # Koyu tema: kömür zemin; menü tersine döner (açık hap, siyah seçili öğe). Pastel bloklar aynı kalır.
    "dark": dict(
        _PASTELS,
        BG="#17161A", SIDEBAR="#F7F3EA", SURFACE="#232127", SURFACE_2="#2D2B32", BORDER="#34313A",
        INPUT_BORDER="#3D3A44", TEXT="#EEEBF2", TITLE="#FFFFFF", TEXT_MUTED="#A29FAB", NAV_TEXT="#5E5B66",
        NAV_ACTIVE_BG="#151515", NAV_ACTIVE_TEXT="#FFFFFF", NAV_HOVER="#E9E3D6", BRAND="#151515",
        PRIMARY="#F7F3EA", PRIMARY_TEXT="#F6DB6A", PRIMARY_SOFT="#34324A", PRIMARY_HOVER="#3A3741",
        PRIMARY_PRESSED="#D9D4C9",
        BUTTON_TEXT="#EEEBF2", HEADER_BG="#232127", HEADER_TEXT="#A29FAB", GRID="#34313A", ROW_ALT="#29272D",
        PROGRESS_BG="#34313A", ICON_BG="#34324A",
        GREEN="#6FD3A0", GREEN_SOFT="#1F3A2D", BLUE="#9AA2FF", PURPLE="#B79CFF", AMBER="#F2B45A",
        AMBER_SOFT="#3D3018", RED="#FF8A80", RED_SOFT="#4A2422", GRAY="#8E8B97",
        GRAD_A="#F6DB6A", GRAD_B="#F4A6D2", ON_PRIMARY="#151515",
    ),
}

FONT_NAME = "Urbanist"  # assets/fonts altından yüklenir (bkz. app.ui.app.load_fonts)
FONT_FAMILY = '"Urbanist", "Segoe UI", "DejaVu Sans", sans-serif'
CURRENT = "light"

# Modül düzeyi adlar (apply ile doldurulur); tür denetimi ve IDE için ilk değerler açık tema.
BG = SIDEBAR = SURFACE = SURFACE_2 = BORDER = INPUT_BORDER = TEXT = TITLE = TEXT_MUTED = NAV_TEXT = ""
PRIMARY = PRIMARY_TEXT = PRIMARY_SOFT = PRIMARY_HOVER = BUTTON_TEXT = HEADER_BG = HEADER_TEXT = GRID = ""
ROW_ALT = PROGRESS_BG = ICON_BG = GREEN = GREEN_SOFT = BLUE = PURPLE = AMBER = AMBER_SOFT = RED = ""
RED_SOFT = GRAY = GRAD_A = GRAD_B = ON_PRIMARY = ""
NAV_ACTIVE_BG = NAV_ACTIVE_TEXT = NAV_HOVER = BRAND = PRIMARY_PRESSED = ""
BUTTER = PINK = SAGE = LAV = PEACH = CORAL = MINT = STONE = INK = ON_PASTEL = ""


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
* {{ font-family: {FONT_FAMILY}; font-size: 10.5pt; color: {TEXT}; }}
QMainWindow, QWidget#Page, QWidget#Main, QWidget#Central, QStackedWidget, QScrollArea,
QScrollArea > QWidget > QWidget, QDialog {{ background: {BG}; }}

/* Yüzen hap menü */
QFrame#Sidebar {{ background: {SIDEBAR}; border-radius: 34px; }}
QFrame#Sidebar QLabel {{ background: transparent; }}
QLabel#Brand {{ color: {BRAND}; font-size: 15pt; font-weight: 700; }}
QLabel#BrandSub {{ color: {NAV_TEXT}; font-size: 9pt; }}
QLabel#BrandDot {{ background: {BUTTER}; border-radius: 19px; color: {INK}; font-size: 14pt; font-weight: 800; }}
QPushButton#Nav {{ text-align: left; padding: 11px 16px; border-radius: 21px; background: transparent;
                   color: {NAV_TEXT}; font-weight: 600; font-size: 10.5pt; }}
QPushButton#Nav:hover {{ background: {NAV_HOVER}; color: {NAV_ACTIVE_BG if CURRENT == "light" else INK}; }}
QPushButton#Nav:checked {{ background: {NAV_ACTIVE_BG}; color: {NAV_ACTIVE_TEXT}; }}
QFrame#RailCard {{ background: {BUTTER}; border-radius: 24px; }}
QFrame#RailCard QLabel {{ color: {ON_PASTEL}; background: transparent; }}

/* Başlıklar */
QLabel#PageTitle {{ font-size: 26pt; font-weight: 500; color: {TITLE}; }}
QLabel#PageSubtitle, QLabel#Muted {{ color: {TEXT_MUTED}; }}
QLabel#SectionTitle {{ font-size: 13pt; font-weight: 600; color: {TITLE}; }}
QLabel#Metric {{ font-size: 28pt; font-weight: 500; color: {TITLE}; }}
QLabel#CardTitle {{ font-weight: 700; color: {TITLE}; }}

/* Kartlar ve satırlar */
QFrame#Card {{ background: {SURFACE}; border: 0; border-radius: 26px; }}
QFrame#Card QLabel, QFrame#Card QCheckBox {{ background: transparent; }}
QFrame#Row {{ background: {BG}; border: 1.5px solid transparent; border-radius: 22px; }}
QFrame#Row:hover {{ border-color: {TEXT}; }}
QFrame#Row QLabel {{ background: transparent; }}
QLabel#Badge {{ border-radius: 10px; padding: 4px 11px; font-size: 8.5pt; font-weight: 700; }}
QLabel#Notice {{ background: {AMBER_SOFT}; border: 0; border-radius: 18px; padding: 11px 16px; color: {TEXT}; }}

/* Hap butonlar */
QPushButton {{ border: 0; border-radius: 17px; padding: 8px 18px; min-height: 20px; background: {SURFACE_2};
               color: {BUTTON_TEXT}; font-weight: 700; }}
QPushButton:hover {{ background: {PRIMARY_HOVER}; }}
QPushButton:disabled {{ color: {TEXT_MUTED}; }}
QPushButton#Primary {{ background: {PRIMARY}; color: {ON_PRIMARY}; }}
QPushButton#Primary:hover {{ background: {PRIMARY_PRESSED}; color: {ON_PRIMARY}; }}
QPushButton#Danger {{ color: {RED}; }}
QPushButton#Ghost {{ background: transparent; border: 1.5px solid {TEXT}; }}
QPushButton#IconButton {{ padding: 0; min-width: 42px; max-width: 64px; min-height: 42px; max-height: 42px;
                          border-radius: 21px; background: {SURFACE}; font-size: 12pt; }}
QPushButton#IconButton:hover {{ background: {PRIMARY_HOVER}; }}
QPushButton#Link {{ background: transparent; color: {PRIMARY_TEXT}; padding: 4px 0; text-align: left;
                    font-weight: 700; }}
QPushButton#Link:hover {{ text-decoration: underline; }}
QToolButton {{ background: {SURFACE_2}; border: 0; border-radius: 10px; padding: 4px 9px; color: {TEXT_MUTED}; }}
QToolButton:hover {{ background: {PRIMARY_HOVER}; color: {TEXT}; }}

/* Girdi alanları */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit, QDateEdit {{
    background: {SURFACE}; border: 1.5px solid {INPUT_BORDER}; border-radius: 19px; padding: 8px 14px;
    selection-background-color: {LAV}; selection-color: {INK}; }}
QTextEdit, QPlainTextEdit {{ background: {SURFACE}; border: 1.5px solid {INPUT_BORDER}; border-radius: 18px;
    padding: 8px 12px; selection-background-color: {LAV}; selection-color: {INK}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateTimeEdit:focus, QDateEdit:focus,
QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {TEXT}; }}
QLineEdit#Search {{ border: 0; border-radius: 21px; padding: 10px 18px; min-height: 22px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px;
    selection-background-color: {PRIMARY_SOFT}; selection-color: {TEXT}; padding: 4px; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url({arrow_down}); width: 10px; height: 10px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QDateTimeEdit::up-button, QDateTimeEdit::down-button {{ background: transparent; border: none; width: 20px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateTimeEdit::up-arrow {{ image: url({arrow_up}); width: 8px; height: 8px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateTimeEdit::down-arrow {{ image: url({arrow_down}); width: 8px;
    height: 8px; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 2px solid {TEXT};
                        background: transparent; }}
QCheckBox::indicator:checked {{ background: {PRIMARY}; border-color: {PRIMARY}; image: url({check}); }}
QProgressBar {{ border: 0; background: {PROGRESS_BG}; border-radius: 6px; max-height: 12px; min-height: 12px; }}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 6px; }}

/* Tablolar, listeler, sekmeler */
QTableView, QTableWidget {{ background: {SURFACE}; border: 0; border-radius: 22px;
    gridline-color: {GRID}; alternate-background-color: {ROW_ALT}; selection-background-color: {PRIMARY_SOFT};
    selection-color: {TEXT}; }}
QHeaderView::section {{ background: {HEADER_BG}; color: {HEADER_TEXT}; border: 0; border-bottom: 1px solid {BORDER};
                        padding: 10px; font-weight: 700; text-align: left; }}
QTableView::item {{ padding: 4px 8px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 14px; }}
QListWidget::item:selected {{ background: {PRIMARY_SOFT}; color: {TEXT}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {TEXT_MUTED}; padding: 8px 18px; margin-right: 6px; min-height: 18px;
                border-radius: 15px; font-weight: 700; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {ON_PRIMARY}; background: {PRIMARY}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {BORDER}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QToolTip {{ background: {INK}; color: #FFFFFF; border: 0; padding: 6px 9px; }}
QSplitter::handle {{ background: transparent; }}
QStatusBar {{ color: {TEXT_MUTED}; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 14px; border-radius: 8px; }}
QMenu::item:selected {{ background: {PRIMARY_SOFT}; }}
"""
