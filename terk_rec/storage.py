"""Анкеты: хранение, загрузка, сохранение записей на диск."""
from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import numpy as np

from . import naming

SAMPLE_RATE = 44100


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".local" / "share")
    path = Path(base) / "TerkRec" / "profiles"
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class Profile:
    speaker: str
    gender: str  # m / f
    age: str  # young / mid / old
    lang: str  # blk
    source_file: str
    wav_dir: str
    text_dir: str
    phrases: list[str]
    device: str = ""  # пусто = микрофон по умолчанию
    chars_per_sec: float = 14.0
    min_sec: float = 3.0
    max_sec: float = 10.0
    position: int = 0
    done: list[int] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    total: int = 0  # число фраз (чтобы список анкет не грузил сами фразы)

    # ----- имена -----
    def prefix(self) -> str:
        return f"{naming.clean_lang(self.lang)}_{naming.translit(self.speaker)}_{self.gender}_{self.age}"

    def fid(self, index: int) -> str:
        return naming.file_id(self.lang, self.speaker, self.gender, self.age, index + 1)

    def wav_path(self, index: int) -> Path:
        return Path(self.wav_dir) / f"{self.fid(index)}.wav"

    def txt_path(self, index: int) -> Path:
        return Path(self.text_dir) / f"{self.fid(index)}.txt"

    def meta_path(self) -> Path:
        return Path(self.text_dir) / f"metadata_{self.prefix()}.csv"

    def title(self) -> str:
        return f"{self.lang} · {self.speaker} · {self.gender}/{self.age}"

    def count(self) -> int:
        return len(self.phrases) or self.total

    # ----- прогресс -----
    def is_done(self, index: int) -> bool:
        return index in self.done

    def refresh_done(self) -> None:
        """Считаем записанными только те фразы, чей wav реально есть на диске."""
        self.done = sorted(i for i in set(self.done) if 0 <= i < len(self.phrases) and self.wav_path(i).is_file())

    def next_pending(self, start: int) -> int | None:
        n = len(self.phrases)
        done = set(self.done)
        for i in list(range(start, n)) + list(range(0, start)):
            if i not in done:
                return i
        return None

    # ----- файлы анкеты -----
    def path(self) -> Path:
        return app_dir() / f"{self.id}.json"

    def phrases_path(self) -> Path:
        return app_dir() / f"{self.id}.phrases"

    def save(self) -> None:
        """Прогресс пишется часто, поэтому он лёгкий; фразы лежат отдельно и пишутся один раз."""
        data = asdict(self)
        phrases = data.pop("phrases")
        if phrases:
            data["total"] = len(phrases)
            pf = self.phrases_path()
            if not pf.exists():
                pf.write_text(json.dumps(phrases, ensure_ascii=False), encoding="utf-8")
        tmp = self.path().with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path())

    def delete_profile_file(self) -> None:
        for p in (self.path(), self.phrases_path()):
            try:
                p.unlink()
            except FileNotFoundError:
                pass

    # ----- запись на диск -----
    def save_take(self, index: int, audio: np.ndarray) -> None:
        import soundfile as sf

        Path(self.wav_dir).mkdir(parents=True, exist_ok=True)
        Path(self.text_dir).mkdir(parents=True, exist_ok=True)
        wav = self.wav_path(index)
        tmp = wav.with_name(wav.stem + ".part.wav")
        sf.write(str(tmp), audio, SAMPLE_RATE, subtype="PCM_16")
        os.replace(tmp, wav)
        self.txt_path(index).write_text(self.phrases[index] + "\n", encoding="utf-8")
        is_new = index not in self.done
        if is_new:
            self.done.append(index)
            self.done.sort()
        meta = self.meta_path()
        if is_new and meta.exists():
            with meta.open("a", encoding="utf-8") as f:  # не переписываем весь файл на каждой фразе
                f.write(self._meta_line(index))
        else:
            self.write_metadata()

    def delete_take(self, index: int) -> None:
        for p in (self.wav_path(index), self.txt_path(index)):
            try:
                p.unlink()
            except FileNotFoundError:
                pass
        if index in self.done:
            self.done.remove(index)
        self.write_metadata()

    def _meta_line(self, index: int) -> str:
        text = re.sub(r"\s*\|\s*", " ", self.phrases[index])
        return f"{self.fid(index)}|{text}|{text}\n"

    def write_metadata(self) -> None:
        """metadata_<префикс>.csv в формате LJSpeech: id|текст|текст."""
        Path(self.text_dir).mkdir(parents=True, exist_ok=True)
        lines = "".join(self._meta_line(i) for i in sorted(self.done))
        self.meta_path().write_text(lines, encoding="utf-8")

    # ----- редактирование анкеты -----
    def apply_edit(self, speaker: str, gender: str, age: str, lang: str,
                   wav_dir: str, text_dir: str, device: str) -> int:
        """Меняет данные анкеты и переименовывает/переносит уже записанные файлы.

        Возвращает число перенесённых файлов. При ошибке всё возвращается назад.
        """
        cand = replace(self, speaker=speaker, gender=gender, age=age, lang=naming.clean_lang(lang),
                       wav_dir=wav_dir, text_dir=text_dir, device=device)
        jobs: list[tuple[Path, Path]] = []
        for i in self.done:
            for old, new in ((self.wav_path(i), cand.wav_path(i)), (self.txt_path(i), cand.txt_path(i))):
                if old != new and old.exists():
                    if new.exists():
                        raise FileExistsError(f"Файл уже существует: {new}")
                    jobs.append((old, new))
        moved: list[tuple[Path, Path]] = []
        try:
            for old, new in jobs:
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(new))
                moved.append((old, new))
        except Exception:
            for old, new in reversed(moved):
                try:
                    shutil.move(str(new), str(old))
                except Exception:
                    pass
            raise
        old_meta = self.meta_path()
        for name in ("speaker", "gender", "age", "lang", "wav_dir", "text_dir", "device"):
            setattr(self, name, getattr(cand, name))
        if self.phrases and self.done:
            self.write_metadata()
        if old_meta != self.meta_path():
            try:
                old_meta.unlink()
            except FileNotFoundError:
                pass
        return len(moved)


def load_profile(path: Path, light: bool = False) -> Profile:
    """light=True: без фраз и без проверки файлов — для быстрого списка анкет."""
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {k: v for k, v in data.items() if k in Profile.__dataclass_fields__}
    legacy = known.get("phrases")  # старый формат: фразы лежали внутри json
    known["phrases"] = []
    prof = Profile(**known)
    if legacy:
        prof.phrases = legacy
        prof.total = len(legacy)
    elif not light:
        pf = prof.phrases_path()
        prof.phrases = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else []
    if light and legacy:
        prof.phrases = []
    if not light:
        prof.refresh_done()
    return prof


def list_profiles() -> list[Profile]:
    out: list[Profile] = []
    for p in sorted(app_dir().glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            out.append(load_profile(p, light=True))
        except Exception:
            continue
    return out
