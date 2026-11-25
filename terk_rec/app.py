"""Terk Rec: интерфейс. Старт -> анкета -> запись."""
from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__, naming
from .audio import Recorder, check_quality, list_input_devices, play, stop_playback, trim_silence
from .readers import FILE_FILTER, ReadError, read_text_file
from .splitter import split_phrases
from .storage import SAMPLE_RATE, Profile, list_profiles
from .widgets import WaveWidget

STYLE = """
QWidget { font-size: 14px; }
QMainWindow, QStackedWidget, QWidget#page { background: #15171c; color: #e8eaed; }
QLabel { color: #e8eaed; }
QLineEdit, QComboBox, QDoubleSpinBox, QListWidget {
    background: #1f222a; color: #e8eaed; border: 1px solid #343846; border-radius: 6px; padding: 6px;
}
QListWidget::item { padding: 8px; }
QListWidget::item:selected { background: #2d5bd4; }
QGroupBox { color: #9aa3b2; border: 1px solid #2a2e38; border-radius: 8px; margin-top: 10px; padding: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QPushButton { background: #2a2e38; color: #e8eaed; border: 1px solid #3a4050; border-radius: 8px; padding: 9px 14px; }
QPushButton:hover { background: #343a48; }
QPushButton:disabled { color: #6b7280; }
QPushButton#primary { background: #2d5bd4; border-color: #2d5bd4; font-weight: 600; }
QPushButton#primary:hover { background: #3a6af0; }
QPushButton#rec { background: #d93a3f; border-color: #d93a3f; font-weight: 600; }
QPushButton#rec:hover { background: #f04b50; }
QProgressBar { background: #1f222a; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }
QProgressBar::chunk { background: #3ddc84; border-radius: 4px; }
"""


def warn(parent, title: str, text: str) -> None:
    QMessageBox.warning(parent, title, text)


# ---------------------------------------------------------------- старт ---
class StartPage(QWidget):
    new_requested = Signal()
    open_requested = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self._profiles: list[Profile] = []

        title = QLabel("Terk Rec")
        tf = QFont()
        tf.setPointSize(26)
        tf.setBold(True)
        title.setFont(tf)
        sub = QLabel("Быстрая запись голоса для обучения TTS")
        sub.setStyleSheet("color:#9aa3b2")

        self.listw = QListWidget()
        self.listw.itemDoubleClicked.connect(lambda _i: self._open())
        self.empty = QLabel("Пока нет анкет. Нажмите «Создать анкету».")
        self.empty.setStyleSheet("color:#9aa3b2")

        b_new = QPushButton("Создать анкету")
        b_new.setObjectName("primary")
        b_new.clicked.connect(self.new_requested.emit)
        self.b_open = QPushButton("Продолжить")
        self.b_open.clicked.connect(self._open)
        self.b_del = QPushButton("Удалить анкету")
        self.b_del.clicked.connect(self._delete)

        row = QHBoxLayout()
        row.addWidget(b_new)
        row.addStretch(1)
        row.addWidget(self.b_del)
        row.addWidget(self.b_open)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 30, 40, 30)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(14)
        lay.addWidget(QLabel("Сохранённые анкеты"))
        lay.addWidget(self.listw, 1)
        lay.addWidget(self.empty)
        lay.addLayout(row)

    def refresh(self) -> None:
        self._profiles = list_profiles()
        self.listw.clear()
        for p in self._profiles:
            total = len(p.phrases)
            item = QListWidgetItem(f"{p.title()}      записано {len(p.done)} из {total}")
            self.listw.addItem(item)
        has = bool(self._profiles)
        self.empty.setVisible(not has)
        self.b_open.setEnabled(has)
        self.b_del.setEnabled(has)
        if has:
            self.listw.setCurrentRow(0)

    def _current(self) -> Profile | None:
        row = self.listw.currentRow()
        return self._profiles[row] if 0 <= row < len(self._profiles) else None

    def _open(self) -> None:
        prof = self._current()
        if prof:
            self.open_requested.emit(prof)

    def _delete(self) -> None:
        prof = self._current()
        if not prof:
            return
        ok = QMessageBox.question(
            self,
            "Удалить анкету",
            f"Удалить анкету «{prof.title()}»?\n\nЗаписанные файлы (wav и txt) останутся на диске.",
        )
        if ok == QMessageBox.Yes:
            prof.delete_profile_file()
            self.refresh()


# --------------------------------------------------------------- анкета ---
class ProfileForm(QWidget):
    created = Signal(object)
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("page")

        title = QLabel("Новая анкета")
        tf = QFont()
        tf.setPointSize(20)
        tf.setBold(True)
        title.setFont(tf)

        self.lang = QLineEdit("blk")
        self.lang.setMaxLength(8)
        self.speaker = QLineEdit()
        self.speaker.setPlaceholderText("например: Аслан")
        self.gender = QComboBox()
        for k, v in naming.GENDERS.items():
            self.gender.addItem(v, k)
        self.age = QComboBox()
        for a in naming.AGES:
            self.age.addItem(a, a)
        self.age.setCurrentIndex(1)

        self.source = QLineEdit()
        self.wav_dir = QLineEdit()
        self.text_dir = QLineEdit()
        self.device = QComboBox()
        self.device.addItem("Микрофон по умолчанию", "")
        try:
            for label, _idx in list_input_devices():
                self.device.addItem(label, label)
        except Exception:
            pass

        self.cps = QDoubleSpinBox()
        self.cps.setRange(5, 30)
        self.cps.setValue(14)
        self.cps.setSuffix(" симв/с")
        self.min_sec = QDoubleSpinBox()
        self.min_sec.setRange(1, 20)
        self.min_sec.setValue(3)
        self.min_sec.setSuffix(" с")
        self.max_sec = QDoubleSpinBox()
        self.max_sec.setRange(2, 30)
        self.max_sec.setValue(10)
        self.max_sec.setSuffix(" с")

        form = QFormLayout()
        form.addRow("Код языка", self.lang)
        form.addRow("Имя диктора", self.speaker)
        form.addRow("Пол", self.gender)
        form.addRow("Возраст", self.age)
        form.addRow("Файл с текстом", self._with_browse(self.source, self._pick_source))
        form.addRow("Папка для аудио (wav)", self._with_browse(self.wav_dir, lambda: self._pick_dir(self.wav_dir)))
        form.addRow("Папка для текстов (txt)", self._with_browse(self.text_dir, lambda: self._pick_dir(self.text_dir)))
        form.addRow("Микрофон", self.device)

        adv = QGroupBox("Разбивка на фразы")
        af = QFormLayout(adv)
        af.addRow("Скорость вашей речи", self.cps)
        af.addRow("Минимум", self.min_sec)
        af.addRow("Максимум", self.max_sec)

        b_back = QPushButton("Назад")
        b_back.clicked.connect(self.cancelled.emit)
        b_go = QPushButton("Создать и начать")
        b_go.setObjectName("primary")
        b_go.clicked.connect(self._create)
        row = QHBoxLayout()
        row.addWidget(b_back)
        row.addStretch(1)
        row.addWidget(b_go)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 24, 40, 24)
        lay.addWidget(title)
        lay.addLayout(form)
        lay.addWidget(adv)
        lay.addStretch(1)
        lay.addLayout(row)

    def reset(self) -> None:
        self.source.clear()

    @staticmethod
    def _with_browse(edit: QLineEdit, slot) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(edit, 1)
        b = QPushButton("Обзор…")
        b.clicked.connect(slot)
        h.addWidget(b)
        return w

    def _pick_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Файл с текстом", "", FILE_FILTER)
        if path:
            self.source.setText(path)

    def _pick_dir(self, edit: QLineEdit) -> None:
        path = QFileDialog.getExistingDirectory(self, "Выберите папку", edit.text() or "")
        if path:
            edit.setText(path)

    def _create(self) -> None:
        speaker = self.speaker.text().strip()
        if not speaker:
            return warn(self, "Анкета", "Укажите имя диктора.")
        if not self.lang.text().strip():
            return warn(self, "Анкета", "Укажите код языка, например blk.")
        src = self.source.text().strip()
        wav_dir = self.wav_dir.text().strip()
        text_dir = self.text_dir.text().strip()
        if not src:
            return warn(self, "Анкета", "Выберите файл с текстом.")
        if not wav_dir or not text_dir:
            return warn(self, "Анкета", "Выберите обе папки: для аудио и для текстов.")
        if Path(wav_dir).resolve() == Path(text_dir).resolve():
            return warn(self, "Анкета", "Аудио и тексты должны лежать в разных папках.")
        if self.min_sec.value() >= self.max_sec.value():
            return warn(self, "Анкета", "Минимум должен быть меньше максимума.")

        try:
            raw = read_text_file(src)
        except ReadError as e:
            return warn(self, "Не удалось прочитать файл", str(e))
        phrases = split_phrases(raw, self.cps.value(), self.min_sec.value(), self.max_sec.value())
        if not phrases:
            return warn(self, "Анкета", "В файле не нашлось текста для разбивки.")

        prof = Profile(
            speaker=speaker,
            gender=self.gender.currentData(),
            age=self.age.currentData(),
            lang=naming.clean_lang(self.lang.text()),
            source_file=src,
            wav_dir=wav_dir,
            text_dir=text_dir,
            phrases=phrases,
            device=self.device.currentData() or "",
            chars_per_sec=self.cps.value(),
            min_sec=self.min_sec.value(),
            max_sec=self.max_sec.value(),
        )
        minutes = sum(len(p) for p in phrases) / self.cps.value() / 60
        msg = f"Получилось {len(phrases)} уникальных фраз, примерно {minutes:.0f} мин речи."
        if prof.wav_path(0).exists():
            msg += "\n\nВнимание: в папке уже есть файлы с такими именами, они будут перезаписаны."
        if QMessageBox.question(self, "Анкета готова", msg + "\n\nНачать запись?") != QMessageBox.Yes:
            return
        prof.save()
        self.created.emit(prof)


# --------------------------------------------------------------- запись ---
class RecordPage(QWidget):
    back = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self.setFocusPolicy(Qt.StrongFocus)
        self.profile: Profile | None = None
        self.recorder: Recorder | None = None
        self.mic_ok = False
        self.index = 0
        self.take = None  # numpy int16, ещё не сохранённая запись
        self._play_until = 0.0

        self.header = QLabel()
        self.header.setStyleSheet("color:#9aa3b2")
        self.counter = QLabel()
        self.counter.setStyleSheet("color:#9aa3b2")
        self.saved_mark = QLabel()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)

        self.phrase = QLabel()
        self.phrase.setWordWrap(True)
        self.phrase.setAlignment(Qt.AlignCenter)
        pf = QFont()
        pf.setPointSize(24)
        self.phrase.setFont(pf)
        self.phrase.setMinimumHeight(150)
        self.est = QLabel()
        self.est.setAlignment(Qt.AlignCenter)
        self.est.setStyleSheet("color:#9aa3b2")
        self.upnext = QLabel()
        self.upnext.setWordWrap(True)
        self.upnext.setAlignment(Qt.AlignCenter)
        self.upnext.setStyleSheet("color:#6b7280")

        self.wave = WaveWidget()
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)

        def btn(text: str, slot, name: str = "") -> QPushButton:
            b = QPushButton(text)
            b.setFocusPolicy(Qt.NoFocus)  # чтобы Пробел/Enter не нажимали кнопки
            if name:
                b.setObjectName(name)
            b.clicked.connect(slot)
            return b

        self.b_rec = btn("● Запись / Стоп   [Пробел]", self.toggle_record, "rec")
        self.b_save = btn("✔ Сохранить и дальше   [Enter]", self.save_and_next, "primary")
        self.b_play = btn("▶ Прослушать   [V]", self.play_current)
        self.b_del = btn("✖ Удалить   [Del]", self.discard)
        self.b_prev = btn("← Назад", self.go_prev)
        self.b_next = btn("Пропустить →", self.go_next)
        self.b_exit = btn("К анкетам", self._leave_clicked)

        top = QHBoxLayout()
        top.addWidget(self.header, 1)
        top.addWidget(self.counter)
        top.addWidget(self.b_exit)

        main_btns = QHBoxLayout()
        for b in (self.b_rec, self.b_save, self.b_play, self.b_del):
            main_btns.addWidget(b)
        nav = QHBoxLayout()
        nav.addWidget(self.b_prev)
        nav.addStretch(1)
        nav.addWidget(self.saved_mark)
        nav.addStretch(1)
        nav.addWidget(self.b_next)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 20, 30, 20)
        lay.addLayout(top)
        lay.addWidget(self.progress)
        lay.addSpacing(6)
        lay.addWidget(self.phrase, 1)
        lay.addWidget(self.est)
        lay.addWidget(self.upnext)
        lay.addSpacing(6)
        lay.addWidget(self.wave)
        lay.addWidget(self.status)
        lay.addLayout(main_btns)
        lay.addLayout(nav)

        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)

    # ----- жизненный цикл -----
    def load(self, profile: Profile) -> None:
        self.profile = profile
        profile.refresh_done()
        self.take = None
        self.wave.clear()
        self.header.setText(profile.title())
        start = min(max(profile.position, 0), len(profile.phrases) - 1)
        nxt = profile.next_pending(start)
        self.index = start if nxt is None else nxt
        self.recorder = Recorder(profile.device)
        try:
            self.recorder.open()
            self.mic_ok = True
            self._say("Нажмите Пробел и читайте фразу. Пробел ещё раз — стоп, Enter — сохранить.")
        except Exception as e:  # нет микрофона / занят / нет доступа
            self.mic_ok = False
            self._say(f"Микрофон недоступен: {e}", error=True)
        self._show_phrase()
        self.timer.start()
        self.setFocus()

    def leave(self) -> None:
        self.timer.stop()
        stop_playback_safe()
        if self.recorder:
            self.recorder.close()
            self.recorder = None
        if self.profile:
            self.profile.position = self.index
            self.profile.save()

    def _leave_clicked(self) -> None:
        if self._has_unsaved() and QMessageBox.question(
            self, "Выход", "Есть несохранённая запись. Выйти без сохранения?"
        ) != QMessageBox.Yes:
            self.setFocus()
            return
        self.leave()
        self.back.emit()

    # ----- отображение -----
    def _say(self, text: str, error: bool = False, ok: bool = False) -> None:
        color = "#ff6b6b" if error else ("#3ddc84" if ok else "#c9ced6")
        self.status.setStyleSheet(f"color:{color}")
        self.status.setText(text)

    def _show_phrase(self) -> None:
        p = self.profile
        total = len(p.phrases)
        self.phrase.setText(p.phrases[self.index])
        self.counter.setText(f"Фраза {self.index + 1} / {total}   ·   записано {len(p.done)}")
        self.progress.setMaximum(total)
        self.progress.setValue(len(p.done))
        self.est.setText(f"≈ {len(p.phrases[self.index]) / p.chars_per_sec:.1f} с")
        nxt = p.phrases[self.index + 1] if self.index + 1 < total else ""
        self.upnext.setText(f"дальше: {nxt[:110]}{'…' if len(nxt) > 110 else ''}" if nxt else "")
        if p.is_done(self.index):
            self.saved_mark.setText("✔ уже записано (Del — удалить, V — прослушать)")
            self.saved_mark.setStyleSheet("color:#3ddc84")
        else:
            self.saved_mark.setText("")
        self.wave.clear()
        self.b_prev.setEnabled(self.index > 0)
        self.b_next.setEnabled(self.index + 1 < total)

    def _tick(self) -> None:
        if not self.recorder or not self.mic_ok:
            return
        rec = self.recorder.recording
        self.wave.feed(self.recorder.pop_peaks(), rec)
        if rec:
            self.wave.seconds = self.recorder.seconds

    def _has_unsaved(self) -> bool:
        return self.take is not None or bool(self.recorder and self.recorder.recording)

    # ----- клавиши -----
    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.isAutoRepeat():
            return
        key = e.key()
        if key == Qt.Key_Space:
            self.toggle_record()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self.save_and_next()
        elif key == Qt.Key_Delete:
            self.discard()
        elif key == Qt.Key_V or e.nativeVirtualKey() == 0x56 or e.text().lower() in ("v", "м"):
            self.play_current()  # работает и на русской раскладке
        elif key == Qt.Key_Left:
            self.go_prev()
        elif key == Qt.Key_Right:
            self.go_next()
        else:
            super().keyPressEvent(e)

    # ----- действия -----
    def toggle_record(self) -> None:
        if not self.mic_ok:
            return self._say("Микрофон недоступен — проверьте подключение и права Windows.", error=True)
        if self.recorder.recording:
            self._finish_take()
            return
        stop_playback_safe()
        self.take = None
        self.wave.clear()
        self.recorder.start()
        self._say("● Идёт запись… Пробел — стоп", ok=True)

    def _finish_take(self) -> None:
        audio = self.recorder.stop()
        trimmed = trim_silence(audio)
        problems = check_quality(trimmed)
        if trimmed.size == 0:
            self.take = None
            self.wave.set_static(0.0)
            return self._say("Запись пустая. Нажмите Пробел и повторите.", error=True)
        self.take = trimmed
        self.wave.set_static(trimmed.size / SAMPLE_RATE)
        if problems:
            self._say(f"Запись {trimmed.size / SAMPLE_RATE:.1f} с — внимание: " + "; ".join(problems)
                      + ".  Del — заново, Enter — оставить.", error=True)
        else:
            self._say(f"Запись {trimmed.size / SAMPLE_RATE:.1f} с готова.  Enter — сохранить, V — прослушать, Del — заново.", ok=True)

    def save_and_next(self) -> None:
        if self.recorder and self.recorder.recording:
            self._finish_take()
        if self.take is None:
            return self._say("Сначала запишите фразу (Пробел).", error=True)
        p = self.profile
        try:
            p.save_take(self.index, self.take)
            p.position = self.index
            p.save()
        except Exception as e:
            QMessageBox.critical(self, "Не удалось сохранить", str(e))
            self.setFocus()
            return
        self.take = None
        saved_id = p.fid(self.index)
        nxt = p.next_pending(self.index + 1)
        if nxt is None:
            self._show_phrase()
            self._say("Все фразы записаны. Спасибо!", ok=True)
            QMessageBox.information(self, "Готово", "Все фразы этой анкеты записаны.")
            self.setFocus()
            return
        self.index = nxt
        self._show_phrase()
        self._say(f"Сохранено: {saved_id}", ok=True)

    def discard(self) -> None:
        if self.recorder and self.recorder.recording:
            self.recorder.cancel()
            self.take = None
            self.wave.clear()
            return self._say("Запись удалена. Пробел — записать заново.")
        if self.take is not None:
            self.take = None
            self.wave.clear()
            return self._say("Запись удалена. Пробел — записать заново.")
        if self.profile.is_done(self.index):
            ok = QMessageBox.question(self, "Удалить", "Удалить сохранённую запись этой фразы (wav и txt)?")
            self.setFocus()
            if ok == QMessageBox.Yes:
                self.profile.delete_take(self.index)
                self.profile.save()
                self._show_phrase()
                self._say("Сохранённая запись удалена.")
            return
        self._say("Нечего удалять.")

    def play_current(self) -> None:
        if self.recorder and self.recorder.recording:
            return
        if time.monotonic() < self._play_until:  # повторное V — стоп
            stop_playback_safe()
            self._play_until = 0.0
            return
        audio = self.take
        if audio is None and self.profile.is_done(self.index):
            try:
                import soundfile as sf

                audio, _sr = sf.read(str(self.profile.wav_path(self.index)), dtype="int16")
            except Exception as e:
                return self._say(f"Не удалось открыть файл: {e}", error=True)
        if audio is None:
            return self._say("Нечего слушать: сначала запишите фразу.", error=True)
        try:
            play(audio)
            self._play_until = time.monotonic() + len(audio) / SAMPLE_RATE
        except Exception as e:
            self._say(f"Не удалось воспроизвести: {e}", error=True)

    def go_prev(self) -> None:
        self._move(self.index - 1)

    def go_next(self) -> None:
        self._move(self.index + 1)

    def _move(self, new_index: int) -> None:
        if self._has_unsaved():
            return self._say("Сначала сохраните (Enter) или удалите (Del) текущую запись.", error=True)
        if not 0 <= new_index < len(self.profile.phrases):
            return
        stop_playback_safe()
        self.index = new_index
        self.profile.position = new_index
        self._show_phrase()
        self._say("")


def stop_playback_safe() -> None:
    try:
        stop_playback()
    except Exception:
        pass


# ----------------------------------------------------------------- окно ---
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Terk Rec {__version__} — запись голоса")
        self.resize(1000, 700)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.start = StartPage()
        self.form = ProfileForm()
        self.record = RecordPage()
        for w in (self.start, self.form, self.record):
            self.stack.addWidget(w)

        self.start.new_requested.connect(self._to_form)
        self.start.open_requested.connect(self._to_record)
        self.form.cancelled.connect(self._to_start)
        self.form.created.connect(self._to_record)
        self.record.back.connect(self._to_start)
        self._to_start()

    def _to_start(self) -> None:
        self.start.refresh()
        self.stack.setCurrentWidget(self.start)

    def _to_form(self) -> None:
        self.form.reset()
        self.stack.setCurrentWidget(self.form)

    def _to_record(self, profile: Profile) -> None:
        self.stack.setCurrentWidget(self.record)
        self.record.load(profile)

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.stack.currentWidget() is self.record:
            self.record.leave()
        e.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
