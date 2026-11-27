"""Виджеты: шкала громкости, барс-иллюстрация, аватар."""
from __future__ import annotations

import collections

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .theme import PALETTES, asset

_pixmaps: dict[str, QPixmap] = {}


def themed_pixmap(image_name: str) -> QPixmap:
    if image_name not in _pixmaps:
        _pixmaps[image_name] = QPixmap(str(asset(image_name)))
    return _pixmaps[image_name]


def avatar_pixmap(pal: dict, size: int) -> QPixmap:
    """Круглая мордочка барса для шапки."""
    src = themed_pixmap(pal["image"])
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    if src.isNull():
        return out
    face = src.copy(QRect(150, 150, 400, 400)).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addEllipse(2, 2, size - 4, size - 4)
    p.setClipPath(path)
    p.drawPixmap(0, 0, face)
    p.setClipping(False)
    p.setPen(QPen(QColor(pal["accent"]), 3))
    p.drawEllipse(2, 2, size - 4, size - 4)
    p.end()
    return out


class HeroWidget(QWidget):
    """Большая иллюстрация: тёплый закат (светлая тема) / холодная ночь у моря (тёмная)."""

    def __init__(self, width: int = 300):
        super().__init__()
        self._pal = PALETTES["light"]
        self.setFixedSize(width, int(width * 1000 / 720))

    def set_palette(self, pal: dict) -> None:
        self._pal = pal
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        pm = themed_pixmap(self._pal["image"])
        if pm.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 22, 22)
        p.setClipPath(path)
        p.drawPixmap(self.rect(), pm)
        p.end()


class WaveWidget(QWidget):
    STEP = 5  # ширина столбика + промежуток, px

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(130)
        self._peaks: collections.deque[float] = collections.deque(maxlen=600)
        self._level = 0.0
        self._pal = PALETTES["light"]
        self.recording = False
        self.seconds = 0.0

    def set_palette(self, pal: dict) -> None:
        self._pal = pal
        self.update()

    def clear(self) -> None:
        self._peaks.clear()
        self.seconds = 0.0
        self.update()

    def feed(self, peaks: list[float], recording: bool) -> None:
        """peaks — пики блоков по ~23 мс. Волну двигаем только во время записи."""
        changed = recording != self.recording
        self.recording = recording
        if peaks:
            self._level = max(peaks)
            changed = True
            if recording:
                # один столбик ≈ 4 блока (~90 мс), чтобы волна не бежала слишком быстро
                for i in range(0, len(peaks), 4):
                    self._peaks.append(max(peaks[i : i + 4]))
        elif self._level > 0.002:
            self._level *= 0.85
            changed = True
        if changed or recording:
            self.update()  # в простое не перерисовываем

    def set_static(self, seconds: float) -> None:
        self.recording = False
        self.seconds = seconds
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self._pal
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(pal["border"]), 1))
        p.setBrush(QColor(pal["wave_bg"]))
        p.drawRoundedRect(0, 0, w - 1, h - 1, 14, 14)

        wave_h = h - 24
        mid = wave_h / 2
        n = max(1, (w - 110) // self.STEP)
        peaks = list(self._peaks)[-n:]
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(pal["wave_rec"] if self.recording else pal["wave_idle"]))
        x = 14
        for pk in peaks:
            bar = max(3.0, min(1.0, pk * 2.2) * (wave_h - 14))
            p.drawRoundedRect(QRectF(x, mid - bar / 2, 3, bar), 1.5, 1.5)
            x += self.STEP
        if not peaks:
            p.setBrush(QColor(pal["wave_idle"]))
            p.drawRect(14, int(mid), max(1, w - 130), 1)

        p.setPen(QColor(pal["text"]))
        f = QFont()
        f.setPointSize(16)
        f.setBold(True)
        p.setFont(f)
        t = self.seconds
        p.drawText(w - 98, 0, 84, int(wave_h), Qt.AlignVCenter | Qt.AlignRight,
                   f"{int(t // 60):02d}:{t % 60:04.1f}")

        bar_y = h - 16
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(pal["level_bg"]))
        p.drawRoundedRect(14, bar_y, w - 28, 8, 4, 4)
        lvl = max(0.0, min(1.0, self._level * 1.4))
        p.setBrush(QColor(pal["ok"] if lvl < 0.7 else ("#ffb43c" if lvl < 0.92 else pal["bad"])))
        p.drawRoundedRect(14, bar_y, int((w - 28) * lvl), 8, 4, 4)
        p.end()
