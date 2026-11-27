"""Две темы: светлая (тёплая, барс на закате) и тёмная (холодная, барс у моря ночью)."""
from __future__ import annotations

import sys
from pathlib import Path
from string import Template

LIGHT = dict(
    name="light", bg1="#fff6e9", bg2="#ffd6a8", surface="#fffdf8", surface2="#fff0dc",
    text="#3a2616", muted="#8a6849", accent="#ee8420", accent_hover="#ff9a3c", accent_text="#ffffff",
    rec="#e5484d", rec_hover="#f2616a", border="#edcaa0", ok="#26904f", bad="#cf3338",
    wave_bg="#fff3e2", wave_idle="#d2a97e", wave_rec="#e5484d", level_bg="#f1dcc2",
    select="#ffe1ba", image="bars_warm.jpg", toggle="🌙  Тёмная тема",
)
DARK = dict(
    name="dark", bg1="#070f1d", bg2="#123552", surface="#101e2f", surface2="#172a40",
    text="#e8f3fc", muted="#8fb0c8", accent="#35a7ff", accent_hover="#5cbcff", accent_text="#04121f",
    rec="#ff5a74", rec_hover="#ff7a90", border="#264662", ok="#3ddc97", bad="#ff7487",
    wave_bg="#0b1928", wave_idle="#58788f", wave_rec="#ff5a74", level_bg="#1d3248",
    select="#1f4a73", image="bars_cold.jpg", toggle="☀  Светлая тема",
)
PALETTES = {"light": LIGHT, "dark": DARK}

_QSS = Template("""
QWidget { color: $text; font-size: 14px; }
QWidget#root { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $bg1, stop:1 $bg2); }
QWidget#page, QWidget#topbar, QStackedWidget { background: transparent; }
QLabel { background: transparent; }
QLabel#muted { color: $muted; }
QLabel#h1 { font-size: 30px; font-weight: 700; color: $accent; }
QLabel#h2 { font-size: 21px; font-weight: 700; }
QLabel#brand { font-size: 18px; font-weight: 700; color: $accent; }
QLabel#rowtitle { font-size: 16px; font-weight: 700; }
QLabel#phrase { font-size: 26px; }
QLabel#saved { color: $ok; font-weight: 600; }
QFrame#card { background: $surface; border: 1px solid $border; border-radius: 16px; }
QFrame#card QLabel { background: transparent; }

QLineEdit, QComboBox, QDoubleSpinBox {
    background: $surface; color: $text; border: 1px solid $border; border-radius: 8px; padding: 7px 9px;
    selection-background-color: $accent; selection-color: $accent_text;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus { border: 1px solid $accent; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView {
    background: $surface; color: $text; border: 1px solid $border;
    selection-background-color: $select; selection-color: $text; outline: none;
}
QListWidget { background: transparent; border: none; outline: none; }
QListWidget::item { background: $surface2; border: 1px solid $border; border-radius: 12px; margin: 4px 2px; }
QListWidget::item:selected { background: $select; border: 1px solid $accent; }
QGroupBox { border: 1px solid $border; border-radius: 12px; margin-top: 14px; padding: 12px; background: $surface; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: $muted; }

QPushButton {
    background: $surface2; color: $text; border: 1px solid $border; border-radius: 10px; padding: 9px 15px;
}
QPushButton:hover { border: 1px solid $accent; }
QPushButton:pressed { background: $select; }
QPushButton:disabled { color: $muted; border: 1px solid $border; }
QPushButton#primary { background: $accent; color: $accent_text; border: 1px solid $accent; font-weight: 700; }
QPushButton#primary:hover { background: $accent_hover; }
QPushButton#rec { background: $rec; color: #ffffff; border: 1px solid $rec; font-weight: 700; }
QPushButton#rec:hover { background: $rec_hover; }
QPushButton#theme { border-radius: 16px; padding: 7px 16px; font-weight: 600; }
QPushButton#small { padding: 6px 12px; }

QProgressBar { background: $level_bg; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }
QProgressBar::chunk { border-radius: 4px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $ok); }

QDialog, QMessageBox { background: $surface; }
QMessageBox QLabel { color: $text; font-size: 15px; min-width: 340px; }
QToolTip { background: $surface; color: $text; border: 1px solid $border; padding: 4px; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: $border; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
""")


def stylesheet(p: dict) -> str:
    return _QSS.substitute(p)


def asset(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / name


def load_theme() -> str:
    from PySide6.QtCore import QSettings

    value = QSettings("TerkRec", "TerkRec").value("theme", "light")
    return value if value in PALETTES else "light"


def save_theme(name: str) -> None:
    from PySide6.QtCore import QSettings

    QSettings("TerkRec", "TerkRec").setValue("theme", name)
