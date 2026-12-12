"""Chat cleanup and Unicode normalisation. ``docs/design.md`` section 4.1.

Teencode and abbreviations ("k" for không, "sp" for sản phẩm, "đc" for được)
into plain Vietnamese, word by word and only where the word stands alone,
so "249k" stays money for ITN. Then NFC, before any string comparison
anywhere: the same letter typed on two keyboards is two byte sequences
until it is normalised.

Mock: text typed without diacritics is left as it is. Restoring diacritics
needs a model or a dictionary of the catalogue's words; the advisor reads
"sp nay co ship cod k" well enough meanwhile.
"""

from __future__ import annotations

import re
import unicodedata

#: Whole words only. Ambiguous ones ("a" for anh or ạ, "e" for em) are left alone.
TEENCODE = {
    "k": "không", "ko": "không", "kh": "không", "hok": "không", "hông": "không", "khum": "không",
    "dc": "được", "đc": "được", "dk": "được", "đk": "được",
    "sp": "sản phẩm", "sdt": "số điện thoại", "sđt": "số điện thoại",
    "j": "gì", "vs": "với", "mk": "mình", "mik": "mình", "bn": "bao nhiêu", "bnh": "bao nhiêu",
    "trc": "trước", "ntn": "như thế nào", "r": "rồi", "ms": "mới", "cx": "cũng", "nc": "nói chuyện",
    "ib": "nhắn tin", "tks": "cảm ơn", "thks": "cảm ơn", "okie": "ok", "oke": "ok",
    # Spellings by sound; "ck" (chồng or chuyển khoản) and "a", "e" stay, being two words each.
    "mún": "muốn", "bít": "biết", "wá": "quá", "thui": "thôi", "nhìu": "nhiều", "lun": "luôn",
    "hnay": "hôm nay", "bjo": "bây giờ", "zậy": "vậy", "dzậy": "vậy", "vk": "vợ", "đt": "điện thoại",
}

#: Number words, with and without diacritics, before which a lone "k" is nghìn.
NUMBER_WORDS = {
    "một", "mốt", "hai", "ba", "bốn", "tư", "năm", "lăm", "nhăm", "sáu", "bảy", "bẩy", "tám", "chín", "mười",
    "mươi", "trăm", "linh", "lẻ", "mot", "bon", "tu", "nam", "lam", "sau", "bay", "tam", "chin", "muoi",
    "tram", "le",
}
#: Alone they are also other words ("năm" a year, "ba" a father, "tư" fourth): a run of only these is no price.
WEAK_NUMBERS = {"một", "ba", "tư", "năm", "linh", "lẻ", "mot", "tu", "nam", "le", "sau", "bay", "tam", "lam"}
#: A number after these is a size or a count, so "k" after it still asks: "có size 40 k", "số 3 k".
COUNTED_BY = {"size", "sai", "cỡ", "số", "so", "màu", "mau", "loại", "loai", "bản", "ban", "đôi", "doi",
              "cái", "cai", "chiếc", "chiec", "tháng", "thang", "ngày", "ngay", "lít", "lit", "người", "nguoi",
              "tuổi", "tuoi", "phòng", "phong", "tầng", "mã"}


def _after_number(before: str) -> bool:
    """Whether the text *before* a lone "k" ends in an amount: "249 k", "hai trăm bốn chín k", not "size 40 k"."""
    words = re.findall(r"[\wÀ-ỹđĐ]+", re.split(r"[.!?;\n]", before)[-1].lower())
    run: list[str] = []
    while words and (words[-1].isdigit() or words[-1] in NUMBER_WORDS):
        run.append(words.pop())
    if not run:
        return False
    if words and words[-1] in COUNTED_BY:
        return False
    return any(word.isdigit() for word in run) or bool(set(run) - WEAK_NUMBERS)


_WORD = re.compile(r"(?<![\w.,])([A-Za-zÀ-ỹđĐ]+)(?![\w])")


def nfc(text: str) -> str:
    """Vietnamese diacritics in NFC, so that equal words compare equal."""
    return unicodedata.normalize("NFC", text)


def fold(text: str) -> str:
    """*text* without Vietnamese marks: "đỏ" -> "do"."""
    plain = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return nfc("".join(char for char in plain if not unicodedata.combining(char)))


def unmarked(text: str) -> bool:
    """Whether *text* came without diacritics: speech-to-text or typing that keeps a stray mark at most."""
    letters = [char for char in text if char.isalpha()]
    return sum(char != fold(char) for char in letters) < 0.1 * len(letters)


def clean(text: str) -> tuple[str, bool]:
    """Chat text into plain Vietnamese; and whether anything was teencode."""
    changed = False

    def swap(match: re.Match[str]) -> str:
        nonlocal changed
        word = match.group(1)
        if word.lower() == "k" and _after_number(match.string[:match.start()]):
            return word
        plain = TEENCODE.get(word.lower())
        if plain is None:
            return word
        changed = True
        return plain

    # Zero-width and other format characters (pasted text, some keyboards)
    # would split words and hide digits from the PII patterns.
    visible = "".join(c for c in nfc(text) if unicodedata.category(c) != "Cf")
    cleaned = _WORD.sub(swap, visible)
    return re.sub(r"\s+", " ", cleaned).strip(), changed


def plain(text: str) -> str:
    """Lower case without diacritics, for matching what customers type."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d").replace("Đ", "d"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))
