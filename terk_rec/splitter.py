"""Разбивка текста на короткие фразы (по длительности) без повторов."""
from __future__ import annotations

import re

_SENT_END = re.compile(r"(?<=[.!?…])[\"'»”)\]]*\s+")
_SOFT_BREAK = re.compile(r"(?<=[,;:—–])\s+")


def clean_text(raw: str) -> str:
    """Чистит текст из PDF/DOCX: переносы, номера страниц, лишние пробелы."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    text = text.replace("­", "")  # мягкий перенос
    # слова, перенесённые через дефис в конце строки
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    lines = []
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            lines.append("")
            continue
        if re.fullmatch(r"[\d\s.\-–—]+", s):  # строка из одних цифр (номер страницы)
            continue
        lines.append(s)
    # одиночные переносы строк внутри абзаца -> пробел, пустая строка -> граница абзаца
    text = "\n".join(lines)
    paragraphs = re.split(r"\n{2,}|\n(?=[—–\-] )", text)
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in paragraphs]
    return "\n".join(p for p in paragraphs if p)


def _split_long(piece: str, max_chars: int) -> list[str]:
    """Режет слишком длинный кусок по запятым, затем по словам."""
    if len(piece) <= max_chars:
        return [piece]
    parts = _SOFT_BREAK.split(piece)
    out: list[str] = []
    cur = ""
    for part in parts:
        if len(part) > max_chars:
            if cur:
                out.append(cur)
                cur = ""
            out.extend(_split_by_words(part, max_chars))
            continue
        if cur and len(cur) + 1 + len(part) > max_chars:
            out.append(cur)
            cur = part
        else:
            cur = f"{cur} {part}".strip()
    if cur:
        out.append(cur)
    return out


def _split_by_words(piece: str, max_chars: int) -> list[str]:
    out: list[str] = []
    cur = ""
    for word in piece.split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            out.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        out.append(cur)
    return out


def _key(phrase: str) -> str:
    return re.sub(r"[\W_]+", " ", phrase.lower()).strip()


def split_phrases(
    raw_text: str,
    chars_per_sec: float = 14.0,
    min_sec: float = 3.0,
    max_sec: float = 10.0,
) -> list[str]:
    """Возвращает список уникальных фраз, рассчитанных на min_sec..max_sec речи."""
    min_chars = max(10, int(min_sec * chars_per_sec))
    max_chars = max(min_chars + 10, int(max_sec * chars_per_sec))

    text = clean_text(raw_text)
    sentences: list[str] = []
    for para in text.split("\n"):
        for sent in _SENT_END.split(para):
            sent = sent.strip()
            if sent:
                sentences.extend(_split_long(sent, max_chars))

    # повторяющиеся предложения убираем до склейки, чтобы они не попали в разные фразы
    seen_sent: set[str] = set()
    deduped: list[str] = []
    for sent in sentences:
        k = _key(sent)
        if k and k not in seen_sent:
            seen_sent.add(k)
            deduped.append(sent)
    sentences = deduped

    merged: list[str] = []
    cur = ""
    for sent in sentences:
        if not cur:
            cur = sent
        elif len(cur) < min_chars and len(cur) + 1 + len(sent) <= max_chars:
            cur = f"{cur} {sent}"
        else:
            merged.append(cur)
            cur = sent
    if cur:
        merged.append(cur)

    # слишком короткий хвост приклеиваем к предыдущей фразе, если влезает
    result: list[str] = []
    for ph in merged:
        if result and len(ph) < min_chars and len(result[-1]) + 1 + len(ph) <= max_chars:
            result[-1] = f"{result[-1]} {ph}"
        else:
            result.append(ph)

    seen: set[str] = set()
    unique: list[str] = []
    for ph in result:
        if not re.search(r"[^\W\d_]", ph):  # нет ни одной буквы
            continue
        k = _key(ph)
        if k in seen:
            continue
        seen.add(k)
        unique.append(ph)
    return unique
