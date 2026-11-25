"""Чтение текста из файлов: txt, md, pdf, docx, fb2, epub, html, rtf."""
from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path

SUPPORTED = (".txt", ".md", ".pdf", ".docx", ".fb2", ".epub", ".html", ".htm", ".rtf")
FILE_FILTER = (
    "Тексты (*.txt *.md *.pdf *.docx *.fb2 *.epub *.html *.htm *.rtf);;Все файлы (*.*)"
)


class ReadError(Exception):
    pass


def _read_bytes_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _strip_tags(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style).*?</\1>", " ", markup)
    markup = re.sub(r"(?i)</(p|div|h\d|li|br|tr|title|section)\s*>|<br\s*/?>", "\n\n", markup)
    markup = re.sub(r"<[^>]+>", " ", markup)
    return html.unescape(markup)


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:  # pragma: no cover
        raise ReadError("Не установлен pypdf") from e
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as e:
            raise ReadError("PDF защищён паролем") from e
    pages = [(p.extract_text() or "") for p in reader.pages]
    text = "\n\n".join(pages)
    if not text.strip():
        raise ReadError("В PDF нет текстового слоя (похоже, это скан). Нужен PDF с текстом.")
    return text


def _read_docx(path: Path) -> str:
    try:
        import docx
    except ImportError as e:  # pragma: no cover
        raise ReadError("Не установлен python-docx") from e
    document = docx.Document(str(path))
    return "\n\n".join(p.text for p in document.paragraphs)


def _read_fb2(path: Path) -> str:
    text = _read_bytes_text(path.read_bytes())
    m = re.search(r"(?is)<body.*</body>", text)
    return _strip_tags(m.group(0) if m else text)


def _read_epub(path: Path) -> str:
    parts: list[str] = []
    with zipfile.ZipFile(path) as zf:
        names = sorted(n for n in zf.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
        for name in names:
            parts.append(_strip_tags(_read_bytes_text(zf.read(name))))
    return "\n\n".join(parts)


def _read_rtf(path: Path) -> str:
    raw = path.read_bytes().decode("latin-1")

    def hexrep(m: re.Match) -> str:
        return bytes([int(m.group(1), 16)]).decode("cp1251", errors="ignore")

    raw = re.sub(r"\\'([0-9a-fA-F]{2})", hexrep, raw)
    raw = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), raw)
    raw = re.sub(r"\\par[d]?", "\n\n", raw)
    raw = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", raw)
    raw = re.sub(r"[{}]", "", raw)
    return raw


def read_text_file(path: str | Path) -> str:
    p = Path(path)
    if not p.is_file():
        raise ReadError(f"Файл не найден: {p}")
    ext = p.suffix.lower()
    try:
        if ext == ".pdf":
            return _read_pdf(p)
        if ext == ".docx":
            return _read_docx(p)
        if ext == ".fb2":
            return _read_fb2(p)
        if ext == ".epub":
            return _read_epub(p)
        if ext in (".html", ".htm"):
            return _strip_tags(_read_bytes_text(p.read_bytes()))
        if ext == ".rtf":
            return _read_rtf(p)
        if ext in (".txt", ".md", ""):
            return _read_bytes_text(p.read_bytes())
    except ReadError:
        raise
    except Exception as e:
        raise ReadError(f"Не удалось прочитать файл: {e}") from e
    raise ReadError(f"Формат {ext} не поддерживается. Доступны: {', '.join(SUPPORTED)}")
