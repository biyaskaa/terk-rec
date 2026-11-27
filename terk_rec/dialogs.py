"""Диалоги с читаемым текстом и русскими кнопками (оформление берётся из темы)."""
from __future__ import annotations

from PySide6.QtWidgets import QMessageBox


def _box(parent, icon, title: str, text: str, yes: str, no: str | None = None) -> bool:
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    ok = box.addButton(yes, QMessageBox.AcceptRole)
    if no:
        box.addButton(no, QMessageBox.RejectRole)
    box.setDefaultButton(ok)
    box.exec()
    return box.clickedButton() is ok


def info(parent, title: str, text: str) -> None:
    _box(parent, QMessageBox.Information, title, text, "Хорошо")


def warn(parent, title: str, text: str) -> None:
    _box(parent, QMessageBox.Warning, title, text, "Понятно")


def error(parent, title: str, text: str) -> None:
    _box(parent, QMessageBox.Critical, title, text, "Закрыть")


def ask(parent, title: str, text: str, yes: str = "Да", no: str = "Нет") -> bool:
    return _box(parent, QMessageBox.Question, title, text, yes, no)
