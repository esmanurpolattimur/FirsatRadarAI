"""Koyu lacivert tema; mor ve mavi vurgular."""

from __future__ import annotations

BG = "#0d1426"          # pencere arka planı (lacivert)
SIDEBAR = "#0a101f"
SURFACE = "#141d35"     # kart
SURFACE_2 = "#1a2544"   # kart içi / hover
BORDER = "#24314f"
TEXT = "#e6e9f2"
TEXT_MUTED = "#8b95b2"
PURPLE = "#8b5cf6"
BLUE = "#3b82f6"
GREEN = "#22c55e"
AMBER = "#f59e0b"
RED = "#ef4444"
GRAY = "#64748b"

FONT_FAMILY = '"Segoe UI", "Inter", "DejaVu Sans", sans-serif'

STYLESHEET = f"""
* {{ font-family: {FONT_FAMILY}; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QWidget#Page, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; }}
QWidget#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
QLabel#Brand {{ font-size: 14pt; font-weight: 700; padding: 18px 16px 4px 16px; }}
QLabel#BrandSub {{ color: {TEXT_MUTED}; font-size: 8.5pt; padding: 0 16px 14px 16px; }}
QListWidget#Nav {{ background: transparent; border: none; outline: none; padding: 4px 8px; }}
QListWidget#Nav::item {{ padding: 8px 10px; border-radius: 6px; color: {TEXT_MUTED}; margin: 1px 0; }}
QListWidget#Nav::item:hover {{ background: {SURFACE}; color: {TEXT}; }}
QListWidget#Nav::item:selected {{ background: {SURFACE_2}; color: {TEXT}; border-left: 3px solid {PURPLE}; }}
QLabel#PageTitle {{ font-size: 17pt; font-weight: 700; }}
QLabel#PageSubtitle {{ color: {TEXT_MUTED}; }}
QLabel#Muted {{ color: {TEXT_MUTED}; }}
QLabel#SectionTitle {{ font-size: 11pt; font-weight: 600; }}
QFrame#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
QLabel#StatValue {{ font-size: 20pt; font-weight: 700; }}
QLabel#StatLabel {{ color: {TEXT_MUTED}; font-size: 9pt; }}
QLabel#Badge {{ border-radius: 9px; padding: 2px 8px; font-size: 8.5pt; font-weight: 600; }}
QLabel#Notice {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-left: 3px solid {AMBER};
                 border-radius: 6px; padding: 8px 10px; color: {TEXT}; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit, QTextEdit, QPlainTextEdit {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 8px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {PURPLE}; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER}; selection-background-color: {SURFACE_2}; }}
QPushButton {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {PURPLE}; }}
QToolButton {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 5px; padding: 3px 7px;
               color: {TEXT_MUTED}; }}
QToolButton:hover {{ border-color: {PURPLE}; color: {TEXT}; }}
QPushButton#Primary {{ background: {PURPLE}; border-color: {PURPLE}; font-weight: 600; }}
QPushButton#Primary:hover {{ background: #7c4ef0; }}
QTableView {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; gridline-color: {BORDER};
              selection-background-color: {SURFACE_2}; selection-color: {TEXT}; alternate-background-color: #172142; }}
QHeaderView::section {{ background: {SURFACE}; color: {TEXT_MUTED}; border: none; border-bottom: 1px solid {BORDER};
                        padding: 6px 8px; font-weight: 600; }}
QTableView::item {{ padding: 4px 8px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {BORDER}; border-radius: 5px; min-width: 30px; }}
QToolTip {{ background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
QDialog {{ background: {BG}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QDateTimeEdit::up-button, QDateTimeEdit::down-button {{
    background: {SURFACE}; border: none; width: 18px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
    background: {BORDER}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateTimeEdit::up-arrow {{ image: url(ARROW_UP); width: 8px; height: 8px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateTimeEdit::down-arrow {{ image: url(ARROW_DOWN); width: 8px; height: 8px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url(ARROW_DOWN); width: 10px; height: 10px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {TEXT_MUTED}; padding: 8px 14px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom-color: {PURPLE}; }}
"""


def build_stylesheet(arrow_up: str, arrow_down: str) -> str:
    """Ok simgelerinin dosya yollarını stil sayfasına yerleştirir."""
    return STYLESHEET.replace("ARROW_UP", arrow_up).replace("ARROW_DOWN", arrow_down)
