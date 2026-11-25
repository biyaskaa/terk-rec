"""Имена файлов: транслитерация имени диктора и сборка идентификатора."""
from __future__ import annotations

import re

_RU = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ӏ": "", "і": "i", "ў": "u", "ө": "o", "ү": "u",
}

GENDERS = {"m": "Мужской", "f": "Женский"}
AGES = ("young", "mid", "old")


def translit(value: str) -> str:
    out = []
    for ch in value.lower():
        if ch in _RU:
            out.append(_RU[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch)
        elif ch in " -_":
            out.append("_")
    s = re.sub(r"_+", "_", "".join(out)).strip("_")
    return s or "speaker"


def clean_lang(code: str) -> str:
    s = re.sub(r"[^a-z0-9]", "", code.lower())
    return s or "blk"


def file_id(lang: str, speaker: str, gender: str, age: str, number: int) -> str:
    """blk_aslan_m_mid_00001"""
    return f"{clean_lang(lang)}_{translit(speaker)}_{gender}_{age}_{number:05d}"
