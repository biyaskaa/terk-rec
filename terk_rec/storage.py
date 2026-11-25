"""Анкеты: хранение, загрузка, сохранение записей на диск."""
from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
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

    # ----- имена -----
    def fid(self, index: int) -> str:
        return naming.file_id(self.lang, self.speaker, self.gender, self.age, index + 1)

    def wav_path(self, index: int) -> Path:
        return Path(self.wav_dir) / f"{self.fid(index)}.wav"

    def txt_path(self, index: int) -> Path:
        return Path(self.text_dir) / f"{self.fid(index)}.txt"

    def title(self) -> str:
        return f"{self.lang} · {self.speaker} · {self.gender}/{self.age}"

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

    # ----- файл анкеты -----
    def path(self) -> Path:
        return app_dir() / f"{self.id}.json"

    def save(self) -> None:
        tmp = self.path().with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path())

    def delete_profile_file(self) -> None:
        try:
            self.path().unlink()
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
        if index not in self.done:
            self.done.append(index)
            self.done.sort()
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

    def write_metadata(self) -> None:
        """metadata.csv в формате LJSpeech: id|текст|текст."""
        lines = []
        for i in sorted(self.done):
            text = re.sub(r"\s*\|\s*", " ", self.phrases[i])
            lines.append(f"{self.fid(i)}|{text}|{text}")
        Path(self.text_dir).mkdir(parents=True, exist_ok=True)
        (Path(self.text_dir) / "metadata.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_profile(path: Path) -> Profile:
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {k: v for k, v in data.items() if k in Profile.__dataclass_fields__}
    prof = Profile(**known)
    prof.refresh_done()
    return prof


def list_profiles() -> list[Profile]:
    out: list[Profile] = []
    for p in sorted(app_dir().glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            out.append(load_profile(p))
        except Exception:
            continue
    return out
