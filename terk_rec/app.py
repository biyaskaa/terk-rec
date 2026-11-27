"""Terk Rec: интерфейс. Старт -> анкета -> запись."""
from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__, naming
from .audio import Recorder, check_quality, list_input_devices, play, stop_playback, trim_silence
from .dialogs import ask, error, info, warn
from .readers import FILE_FILTER, ReadError, read_text_file
from .splitter import split_phrases
from .storage import SAMPLE_RATE, Profile, list_profiles, load_profile
from .theme import PALETTES, load_theme, save_theme, stylesheet
from .widgets import HeroWidget, WaveWidget, avatar_pixmap


def settings() -> QSettings:
    return QSettings("TerkRec", "TerkRec")


def stop_playback_safe() -> None:
    try:
        stop_playback()
    except Exception:
        pass


# ------------------------------------------------------------ помощники ---
def path_row(parent: QWidget, edit: QLineEdit, mode: str) -> QWidget:
    """Поле пути с кнопкой «Обзор…». mode: 'file' или 'dir'."""

    def pick() -> None:
        if mode == "file":
            path, _ = QFileDialog.getOpenFileName(parent, "Файл с текстом", "", FILE_FILTER)
        else:
            path = QFileDialog.getExistingDirectory(parent, "Выберите папку", edit.text() or "")
        if path:
            edit.setText(path)

    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(edit, 1)
    b = QPushButton("Обзор…")
    b.setObjectName("small")
    b.clicked.connect(pick)
    h.addWidget(b)
    return w


def fill_devices(combo: QComboBox, current: str = "") -> None:
    combo.clear()
    combo.addItem("Микрофон по умолчанию", "")
    try:
        for label, _idx in list_input_devices():
            combo.addItem(label, label)
    except Exception:
        pass
    i = combo.findData(current)
    combo.setCurrentIndex(max(i, 0))


def make_card(layout) -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    frame.setLayout(layout)
    return frame


def make_combos(gender: QComboBox, age: QComboBox) -> None:
    for k, v in naming.GENDERS.items():
        gender.addItem(v, k)
    for a in naming.AGES:
        age.addItem(a, a)
    age.setCurrentIndex(1)


# ---------------------------------------------------------------- старт ---
class StartPage(QWidget):
    new_requested = Signal()
    open_requested = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self._profiles: list[Profile] = []

        self.hero = HeroWidget(300)

        title = QLabel("Terk Rec")
        title.setObjectName("h1")
        sub = QLabel("Быстрая запись голоса для обучения TTS")
        sub.setObjectName("muted")
        head = QLabel("Сохранённые анкеты")
        head.setObjectName("h2")

        self.listw = QListWidget()
        self.listw.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.listw.itemDoubleClicked.connect(self._open_item)
        self.empty = QLabel("Пока нет анкет.\nНажмите «Создать анкету», чтобы начать.")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignCenter)

        b_new = QPushButton("＋  Создать анкету")
        b_new.setObjectName("primary")
        b_new.clicked.connect(self.new_requested.emit)

        right = QVBoxLayout()
        right.addWidget(title)
        right.addWidget(sub)
        right.addSpacing(10)
        right.addWidget(head)
        right.addWidget(self.listw, 1)
        right.addWidget(self.empty, 1)
        right.addWidget(b_new)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(32, 16, 32, 24)
        lay.setSpacing(28)
        lay.addWidget(self.hero, 0, Qt.AlignTop)
        lay.addLayout(right, 1)

    def set_palette(self, pal: dict) -> None:
        self.hero.set_palette(pal)

    def refresh(self) -> None:
        self._profiles = list_profiles()
        self.listw.clear()
        for prof in self._profiles:
            row = self._row(prof)
            item = QListWidgetItem()
            item.setData(Qt.UserRole, prof.id)
            item.setSizeHint(row.sizeHint())
            self.listw.addItem(item)
            self.listw.setItemWidget(item, row)
        has = bool(self._profiles)
        self.listw.setVisible(has)
        self.empty.setVisible(not has)

    def _row(self, prof: Profile) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(14, 10, 12, 10)
        col = QVBoxLayout()
        col.setSpacing(3)
        t = QLabel(prof.title())
        t.setObjectName("rowtitle")
        total = prof.count()
        s = QLabel(f"записано {len(prof.done)} из {total}")
        s.setObjectName("muted")
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setMaximum(max(total, 1))
        bar.setValue(len(prof.done))
        col.addWidget(t)
        col.addWidget(s)
        col.addWidget(bar)
        b_del = QPushButton("Удалить")
        b_del.setObjectName("small")
        b_del.clicked.connect(lambda _=False, p=prof: self._delete(p))
        b_edit = QPushButton("Редактировать")
        b_edit.setObjectName("small")
        b_edit.clicked.connect(lambda _=False, p=prof: self._edit(p))
        b_go = QPushButton("Продолжить")
        b_go.setObjectName("primary")
        b_go.clicked.connect(lambda _=False, p=prof: self.open_requested.emit(p))
        h.addLayout(col, 1)
        h.addWidget(b_del)
        h.addWidget(b_edit)
        h.addWidget(b_go)
        return w

    def _open_item(self, item: QListWidgetItem) -> None:
        pid = item.data(Qt.UserRole)
        for prof in self._profiles:
            if prof.id == pid:
                self.open_requested.emit(prof)
                return

    def _delete(self, prof: Profile) -> None:
        if ask(self, "Удалить анкету",
               f"Удалить анкету «{prof.title()}»?\n\nЗаписанные файлы (wav и txt) останутся на диске.",
               yes="Удалить", no="Отмена"):
            prof.delete_profile_file()
            self.refresh()

    def _edit(self, prof: Profile) -> None:
        try:
            full = load_profile(prof.path())
        except Exception as e:
            return error(self, "Анкета", f"Не удалось открыть анкету: {e}")
        dlg = EditProfileDialog(self, full)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            moved = full.apply_edit(**dlg.values())
            full.save()
        except Exception as e:
            return error(self, "Не удалось сохранить изменения", str(e))
        if moved:
            info(self, "Готово", f"Анкета сохранена. Переименовано или перенесено файлов: {moved}.")
        self.refresh()


# --------------------------------------------------- редактирование анкеты ---
class EditProfileDialog(QDialog):
    def __init__(self, parent, prof: Profile):
        super().__init__(parent)
        self.setWindowTitle("Редактировать анкету")
        self.setMinimumWidth(660)
        self.lang = QLineEdit(prof.lang)
        self.lang.setMaxLength(8)
        self.speaker = QLineEdit(prof.speaker)
        self.gender = QComboBox()
        self.age = QComboBox()
        make_combos(self.gender, self.age)
        self.gender.setCurrentIndex(max(self.gender.findData(prof.gender), 0))
        self.age.setCurrentIndex(max(self.age.findData(prof.age), 0))
        self.wav_dir = QLineEdit(prof.wav_dir)
        self.text_dir = QLineEdit(prof.text_dir)
        self.device = QComboBox()
        fill_devices(self.device, prof.device)

        form = QFormLayout()
        form.addRow("Код языка", self.lang)
        form.addRow("Имя диктора", self.speaker)
        form.addRow("Пол", self.gender)
        form.addRow("Возраст", self.age)
        form.addRow("Папка для аудио (wav)", path_row(self, self.wav_dir, "dir"))
        form.addRow("Папка для текстов (txt)", path_row(self, self.text_dir, "dir"))
        form.addRow("Микрофон", self.device)

        note = QLabel(
            f"Если изменить имя, пол, возраст, язык или папки, уже записанные файлы ({len(prof.done)} шт.) "
            "будут автоматически переименованы и перенесены. Файл с текстом и разбивку фраз изменить нельзя."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)

        b_cancel = QPushButton("Отмена")
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("Сохранить")
        b_ok.setObjectName("primary")
        b_ok.clicked.connect(self._ok)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(b_cancel)
        row.addWidget(b_ok)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addLayout(row)

    def _ok(self) -> None:
        if not self.speaker.text().strip() or not self.lang.text().strip():
            return warn(self, "Анкета", "Имя диктора и код языка не должны быть пустыми.")
        w, t = self.wav_dir.text().strip(), self.text_dir.text().strip()
        if not w or not t:
            return warn(self, "Анкета", "Выберите обе папки: для аудио и для текстов.")
        if Path(w).resolve() == Path(t).resolve():
            return warn(self, "Анкета", "Аудио и тексты должны лежать в разных папках.")
        self.accept()

    def values(self) -> dict:
        return dict(
            speaker=self.speaker.text().strip(),
            gender=self.gender.currentData(),
            age=self.age.currentData(),
            lang=self.lang.text().strip(),
            wav_dir=self.wav_dir.text().strip(),
            text_dir=self.text_dir.text().strip(),
            device=self.device.currentData() or "",
        )


# --------------------------------------------------------- новая анкета ---
class ProfileForm(QWidget):
    created = Signal(object)
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("page")

        title = QLabel("Новая анкета")
        title.setObjectName("h1")

        self.lang = QLineEdit("blk")
        self.lang.setMaxLength(8)
        self.speaker = QLineEdit()
        self.speaker.setPlaceholderText("например: Аслан")
        self.gender = QComboBox()
        self.age = QComboBox()
        make_combos(self.gender, self.age)
        self.source = QLineEdit()
        self.wav_dir = QLineEdit()
        self.text_dir = QLineEdit()
        self.device = QComboBox()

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
        form.setVerticalSpacing(10)
        form.addRow("Код языка", self.lang)
        form.addRow("Имя диктора", self.speaker)
        form.addRow("Пол", self.gender)
        form.addRow("Возраст", self.age)
        form.addRow("Файл с текстом", path_row(self, self.source, "file"))
        form.addRow("Папка для аудио (wav)", path_row(self, self.wav_dir, "dir"))
        form.addRow("Папка для текстов (txt)", path_row(self, self.text_dir, "dir"))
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

        inner = QVBoxLayout()
        inner.setContentsMargins(22, 18, 22, 18)
        inner.addLayout(form)
        inner.addWidget(adv)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(60, 8, 60, 22)
        lay.addWidget(title)
        lay.addWidget(make_card(inner), 1)
        lay.addLayout(row)

    def reset(self) -> None:
        """Вызывается при открытии формы: подставляем прошлые папки и обновляем список микрофонов."""
        s = settings()
        self.source.clear()
        self.speaker.clear()
        self.lang.setText(s.value("last_lang", "blk"))
        self.wav_dir.setText(s.value("last_wav_dir", ""))
        self.text_dir.setText(s.value("last_text_dir", ""))
        fill_devices(self.device)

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
        msg = f"Получилось {len(phrases)} уникальных фраз — примерно {minutes:.0f} мин речи."
        if prof.wav_path(0).exists():
            msg += "\n\nВнимание: в папке уже есть файлы с такими именами, они будут перезаписаны."
        if not ask(self, "Анкета готова", msg + "\n\nНачать запись?", yes="Начать", no="Отмена"):
            return
        s = settings()
        s.setValue("last_lang", prof.lang)
        s.setValue("last_wav_dir", wav_dir)
        s.setValue("last_text_dir", text_dir)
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
        self.pal = PALETTES["light"]
        self.mic_ok = False
        self.index = 0
        self.take = None  # numpy int16, ещё не сохранённая запись
        self._play_until = 0.0
        self._last_status = ("", "info")

        self.header = QLabel()
        self.header.setObjectName("h2")
        self.counter = QLabel()
        self.counter.setObjectName("muted")
        self.saved_mark = QLabel()
        self.saved_mark.setObjectName("saved")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)

        self.phrase = QLabel()
        self.phrase.setObjectName("phrase")
        self.phrase.setWordWrap(True)
        self.phrase.setAlignment(Qt.AlignCenter)
        self.phrase.setMinimumHeight(130)
        self.est = QLabel()
        self.est.setObjectName("muted")
        self.est.setAlignment(Qt.AlignCenter)
        self.upnext = QLabel()
        self.upnext.setObjectName("muted")
        self.upnext.setWordWrap(True)
        self.upnext.setAlignment(Qt.AlignCenter)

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

        self.b_rec = btn("●  Запись / Стоп   [Пробел]", self.toggle_record, "rec")
        self.b_save = btn("✔  Сохранить и дальше   [Enter]", self.save_and_next, "primary")
        self.b_play = btn("▶  Прослушать   [V]", self.play_current)
        self.b_del = btn("✖  Удалить   [Del]", self.discard)
        self.b_prev = btn("←  Назад", self.go_prev, "small")
        self.b_next = btn("Пропустить  →", self.go_next, "small")
        self.b_exit = btn("К анкетам", self._leave_clicked, "small")

        top = QHBoxLayout()
        top.addWidget(self.header, 1)
        top.addWidget(self.counter)
        top.addSpacing(10)
        top.addWidget(self.b_exit)

        text_card = QVBoxLayout()
        text_card.setContentsMargins(24, 16, 24, 14)
        text_card.addWidget(self.phrase, 1)
        text_card.addWidget(self.est)
        text_card.addWidget(self.upnext)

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
        lay.setContentsMargins(36, 6, 36, 20)
        lay.setSpacing(8)
        lay.addLayout(top)
        lay.addWidget(self.progress)
        lay.addWidget(make_card(text_card), 1)
        lay.addWidget(self.wave)
        lay.addWidget(self.status)
        lay.addLayout(main_btns)
        lay.addLayout(nav)

        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)

    # ----- тема -----
    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.wave.set_palette(pal)
        self._say(*self._last_status)

    # ----- жизненный цикл -----
    def load(self, profile: Profile) -> None:
        self.profile = profile
        self.take = None
        self.wave.clear()
        self.header.setText(profile.title())
        if not profile.phrases:
            error(self, "Анкета", "В анкете нет фраз.")
            return self.back.emit()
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
            self._say(f"Микрофон недоступен: {e}", "bad")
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
        if self._has_unsaved() and not ask(
            self, "Выход", "Есть несохранённая запись. Выйти без сохранения?", yes="Выйти", no="Остаться"
        ):
            self.setFocus()
            return
        self.leave()
        self.back.emit()

    # ----- отображение -----
    def _say(self, text: str, kind: str = "info") -> None:
        self._last_status = (text, kind)
        color = {"ok": self.pal["ok"], "bad": self.pal["bad"]}.get(kind, self.pal["text"])
        self.status.setStyleSheet(f"color:{color}; font-weight:600;")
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
        self.saved_mark.setText("✔ уже записано  (Del — удалить, V — прослушать)" if p.is_done(self.index) else "")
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
            return self._say("Микрофон недоступен — проверьте подключение и права Windows.", "bad")
        if self.recorder.recording:
            self._finish_take()
            return
        stop_playback_safe()
        self.take = None
        self.wave.clear()
        self.recorder.start()
        self._say("●  Идёт запись…  Пробел — стоп", "ok")

    def _finish_take(self) -> None:
        audio = self.recorder.stop()
        trimmed = trim_silence(audio)
        if trimmed.size == 0:
            self.take = None
            self.wave.set_static(0.0)
            return self._say("Запись пустая. Нажмите Пробел и повторите.", "bad")
        self.take = trimmed
        secs = trimmed.size / SAMPLE_RATE
        self.wave.set_static(secs)
        problems = check_quality(trimmed)
        if problems:
            self._say(f"Запись {secs:.1f} с — внимание: " + "; ".join(problems)
                      + ".  Del — заново, Enter — оставить.", "bad")
        else:
            self._say(f"Запись {secs:.1f} с готова.  Enter — сохранить, V — прослушать, Del — заново.", "ok")

    def save_and_next(self) -> None:
        if self.recorder and self.recorder.recording:
            self._finish_take()
        if self.take is None:
            return self._say("Сначала запишите фразу (Пробел).", "bad")
        p = self.profile
        try:
            p.save_take(self.index, self.take)
            p.position = self.index
            p.save()
        except Exception as e:
            error(self, "Не удалось сохранить", str(e))
            self.setFocus()
            return
        self.take = None
        saved_id = p.fid(self.index)
        nxt = p.next_pending(self.index + 1)
        if nxt is None:
            self._show_phrase()
            self._say("Все фразы записаны. Спасибо!", "ok")
            info(self, "Готово", "Все фразы этой анкеты записаны.")
            self.setFocus()
            return
        self.index = nxt
        self._show_phrase()
        self._say(f"Сохранено: {saved_id}", "ok")

    def discard(self) -> None:
        if (self.recorder and self.recorder.recording) or self.take is not None:
            if self.recorder:
                self.recorder.cancel()
            self.take = None
            self.wave.clear()
            return self._say("Запись удалена. Пробел — записать заново.")
        if self.profile.is_done(self.index):
            ok = ask(self, "Удалить", "Удалить сохранённую запись этой фразы (wav и txt)?",
                     yes="Удалить", no="Отмена")
            self.setFocus()
            if ok:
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
                return self._say(f"Не удалось открыть файл: {e}", "bad")
        if audio is None:
            return self._say("Нечего слушать: сначала запишите фразу.", "bad")
        try:
            play(audio)
            self._play_until = time.monotonic() + len(audio) / SAMPLE_RATE
        except Exception as e:
            self._say(f"Не удалось воспроизвести: {e}", "bad")

    def go_prev(self) -> None:
        self._move(self.index - 1)

    def go_next(self) -> None:
        self._move(self.index + 1)

    def _move(self, new_index: int) -> None:
        if self._has_unsaved():
            return self._say("Сначала сохраните (Enter) или удалите (Del) текущую запись.", "bad")
        if not 0 <= new_index < len(self.profile.phrases):
            return
        stop_playback_safe()
        self.index = new_index
        self.profile.position = new_index
        self._show_phrase()
        self._say("")


# ----------------------------------------------------------------- окно ---
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Terk Rec {__version__} — запись голоса")
        self.resize(1080, 740)
        self.setMinimumSize(920, 660)

        self.stack = QStackedWidget()
        self.start = StartPage()
        self.form = ProfileForm()
        self.record = RecordPage()
        for w in (self.start, self.form, self.record):
            self.stack.addWidget(w)

        self.avatar = QLabel()
        brand = QLabel("Terk Rec")
        brand.setObjectName("brand")
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("theme")
        self.theme_btn.setFocusPolicy(Qt.NoFocus)  # Пробел не должен переключать тему
        self.theme_btn.clicked.connect(self.toggle_theme)

        top = QWidget()
        top.setObjectName("topbar")
        th = QHBoxLayout(top)
        th.setContentsMargins(22, 12, 22, 4)
        th.addWidget(self.avatar)
        th.addWidget(brand)
        th.addStretch(1)
        th.addWidget(self.theme_btn)

        root = QWidget()
        root.setObjectName("root")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(top)
        v.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.start.new_requested.connect(self._to_form)
        self.start.open_requested.connect(self._to_record)
        self.form.cancelled.connect(self._to_start)
        self.form.created.connect(self._to_record)
        self.record.back.connect(self._to_start)

        self.theme = load_theme()
        self.apply_theme(self.theme)
        self._to_start()

    def apply_theme(self, name: str) -> None:
        self.theme = name
        pal = PALETTES[name]
        QApplication.instance().setStyleSheet(stylesheet(pal))
        self.theme_btn.setText(pal["toggle"])
        self.avatar.setPixmap(avatar_pixmap(pal, 44))
        self.start.set_palette(pal)
        self.record.set_palette(pal)
        save_theme(name)

    def toggle_theme(self) -> None:
        self.apply_theme("dark" if self.theme == "light" else "light")

    def _to_start(self) -> None:
        self.start.refresh()
        self.stack.setCurrentWidget(self.start)

    def _to_form(self) -> None:
        self.form.reset()
        self.stack.setCurrentWidget(self.form)

    def _to_record(self, profile: Profile) -> None:
        if not profile.phrases:  # из списка пришла лёгкая версия — грузим полную
            try:
                profile = load_profile(profile.path())
            except Exception as e:
                return error(self, "Анкета", f"Не удалось открыть анкету: {e}")
        self.stack.setCurrentWidget(self.record)
        self.record.load(profile)

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.stack.currentWidget() is self.record:
            self.record.leave()
        e.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Terk Rec")
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
