"""Шкала громкости: бегущая волна как в голосовых сообщениях + уровень + секунды."""
from __future__ import annotations

import collections

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget


class WaveWidget(QWidget):
    STEP = 5  # ширина столбика + промежуток, px

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(130)
        self._peaks: collections.deque[float] = collections.deque(maxlen=600)
        self._level = 0.0
        self.recording = False
        self.seconds = 0.0

    def clear(self) -> None:
        self._peaks.clear()
        self.seconds = 0.0
        self.update()

    def feed(self, peaks: list[float], recording: bool) -> None:
        """peaks — пики блоков по ~23 мс. Волну двигаем только во время записи."""
        self.recording = recording
        if peaks:
            self._level = max(peaks)
            if recording:
                # один столбик ≈ 4 блока (~90 мс), чтобы волна не бежала слишком быстро
                for i in range(0, len(peaks), 4):
                    self._peaks.append(max(peaks[i : i + 4]))
        else:
            self._level *= 0.85
        self.update()

    def set_static(self, seconds: float) -> None:
        self.recording = False
        self.seconds = seconds
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#1b1d23"))

        wave_h = h - 22
        mid = wave_h / 2
        n = max(1, (w - 90) // self.STEP)
        peaks = list(self._peaks)[-n:]
        color = QColor("#ff5a5f") if self.recording else QColor("#6c7a89")
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        x = 10
        for pk in peaks:
            bar = max(2.0, min(1.0, pk * 2.2) * (wave_h - 10))
            p.drawRoundedRect(x, int(mid - bar / 2), 3, int(bar), 1.5, 1.5)
            x += self.STEP
        if not peaks:
            p.setBrush(QColor("#333845"))
            p.drawRect(10, int(mid), max(1, w - 100), 1)

        # время
        p.setPen(QColor("#ffffff"))
        f = QFont()
        f.setPointSize(16)
        f.setBold(True)
        p.setFont(f)
        t = self.seconds
        label = f"{int(t // 60):02d}:{t % 60:04.1f}"
        p.drawText(w - 82, 0, 76, int(wave_h), Qt.AlignVCenter | Qt.AlignRight, label)

        # полоса уровня микрофона
        bar_y = h - 14
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a2e38"))
        p.drawRoundedRect(10, bar_y, w - 20, 8, 4, 4)
        lvl = max(0.0, min(1.0, self._level * 1.4))
        fill = QColor("#3ddc84") if lvl < 0.7 else (QColor("#ffc93c") if lvl < 0.92 else QColor("#ff5a5f"))
        p.setBrush(fill)
        p.drawRoundedRect(10, bar_y, int((w - 20) * lvl), 8, 4, 4)
        p.end()
