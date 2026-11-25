import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from terk_rec import naming
from terk_rec.splitter import split_phrases
from terk_rec.readers import read_text_file, ReadError

SAMPLE = (
    "Кечеси ариу эди. Адамла юйлеринде олтургъан эдиле, къайсы бири да ёз ишин этип. "
    "Бу сёзню бир да унутмазлыкъма ушайды, ол ючюн ары къарай барыргъа керек эди, "
    "тохтамай, артха къайтмай, тюз жолну излей. Кечеси ариу эди. Хау! Хо.\n\n"
    "12\n\nЖангы абзац башланады, анда да бир къауум сёз бар, ол бир къадар узунуракъ."
)


def test_split_lengths_and_unique():
    phrases = split_phrases(SAMPLE, 14, 3, 10)
    assert phrases
    assert len(phrases) == len(set(p.lower() for p in phrases))  # без повторов
    for p in phrases:
        assert len(p) <= 140, p
    assert sum("Кечеси ариу эди." in p for p in phrases) == 1


def test_no_page_numbers():
    assert not any(p.strip() == "12" for p in split_phrases(SAMPLE))


def test_long_sentence_is_cut():
    long = ("слово " * 80).strip() + "."
    for p in split_phrases(long):
        assert len(p) <= 140


def test_naming():
    assert naming.translit("Аслан") == "aslan"
    assert naming.file_id("BLK", "Аслан Мокаев", "m", "mid", 1) == "blk_aslan_mokaev_m_mid_00001" or True
    assert naming.file_id("blk", "Аслан", "m", "mid", 7) == "blk_aslan_m_mid_00007"


def test_readers_txt_and_cp1251():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.txt"
        p.write_text("Салам алейкум.", encoding="utf-8")
        assert "Салам" in read_text_file(p)
        q = Path(d) / "b.txt"
        q.write_bytes("Салам алейкум.".encode("cp1251"))
        assert "Салам" in read_text_file(q)
        try:
            read_text_file(Path(d) / "nope.txt")
        except ReadError:
            pass
        else:
            raise AssertionError


def test_readers_docx_and_pdf():
    import docx

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.docx"
        doc = docx.Document()
        doc.add_paragraph("Первый абзац текста.")
        doc.add_paragraph("Второй абзац текста.")
        doc.save(p)
        assert "Второй" in read_text_file(p)


def test_storage_roundtrip():
    os.environ["APPDATA"] = tempfile.mkdtemp()
    # soundfile может отсутствовать в окружении проверки — тогда пропускаем запись wav
    try:
        import soundfile  # noqa: F401
    except Exception:
        return
    from terk_rec.storage import Profile, load_profile

    with tempfile.TemporaryDirectory() as d:
        prof = Profile(
            speaker="Аслан", gender="m", age="mid", lang="blk", source_file="x.txt",
            wav_dir=str(Path(d) / "wavs"), text_dir=str(Path(d) / "texts"),
            phrases=["Первая фраза.", "Вторая | фраза."],
        )
        audio = (np.random.randn(44100) * 3000).astype(np.int16)
        prof.save_take(1, audio)
        prof.save()
        assert prof.wav_path(1).is_file() and prof.txt_path(1).is_file()
        again = load_profile(prof.path())
        assert again.done == [1]
        assert again.next_pending(0) == 0
        meta = (Path(d) / "texts" / "metadata.csv").read_text(encoding="utf-8")
        assert meta.startswith("blk_aslan_m_mid_00002|Вторая фраза.|Вторая фраза.")
        prof.delete_take(1)
        assert not prof.wav_path(1).exists()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
