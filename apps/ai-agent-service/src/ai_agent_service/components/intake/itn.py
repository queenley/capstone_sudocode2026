"""Inverse text normalisation, and reading money back out of a reply.

``docs/design.md`` sections 4.1 and 4.5. Two directions, one module, so that
what the customer said and what the guardrail reads are counted the same way.

:func:`normalise`, spoken to written, for a turn on its way in:

- "bốn triệu tám" is 4.800.000, not 4.000.008; "hai trăm bốn chín k" is
  249.000; "một củ hai" is 1.200.000; "hai triệu rưỡi" is 2.500.000;
- a run of three or more bare digits is a digit string: "không chín tám bốn
  ..." is a phone number, 0984...; "bốn mốt" (41) never is;
- "không" before or after a number asks or negates: "bốn triệu tám không
  biết" is 4.800.000 then "không biết", not 4.000.080 (a recogniser writes
  no question mark to end the number);
- "ô đê" followed by a number is an order code: "ô đê ba trăm mười hai
  nghìn bốn trăm năm mươi sáu" is OD312456, not money (catalogue case D13);
- a time with its part of the day before or after it, and a day if one is
  said ("tối mai 8 giờ", "8 giờ tối mai", "chiều thứ bảy 3 giờ rưỡi"), gets
  the moment it means appended in ISO 8601 with +07:00, the form
  ``schedule.callback`` takes (G01); a day alone ("ngày mai", "thứ tư tuần
  sau") gets its date; "bảy giờ tối" gets 19:00 today. Always from the
  virtual clock, never the system clock, because the evaluator runs
  scenarios days apart.

The canonical value goes next to the words it came from, so the model reads
both (section 4.1, step 4); a number replaces its words.

:func:`money_spans`, written to value, for a reply on its way out: every
amount in 5.200.000đ, 5,2 triệu, 5 triệu 2, 4tr890, 249k form, with its value
in VND, so the guard can check each against the tools. :func:`amounts` reads
the same and the spoken forms too ("năm triệu hai trăm nghìn"), through the
same code the customer's words go through.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import NamedTuple

from ..clock import WEEKDAYS as DAY_NAMES
from ..clock import day_label


class Span(NamedTuple):
    start: int
    end: int
    text: str
    value: int


# ── spoken numbers ────────────────────────────────────────────────────────

DIGITS = {
    "không": 0, "linh": 0, "lẻ": 0,
    "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "nhăm": 5,
    "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9,
}
#: "tr" is how a customer types triệu ("năm tr ba" is 5.300.000), "k" how they type nghìn.
SCALES = {"nghìn": 1_000, "ngàn": 1_000, "k": 1_000, "triệu": 1_000_000, "tr": 1_000_000, "củ": 1_000_000,
          "tỷ": 1_000_000_000, "tỉ": 1_000_000_000}
NUMBER_WORDS = set(DIGITS) | set(SCALES) | {"mười", "mươi", "trăm", "rưỡi"}

#: Words that are digits only inside a number: "tư" and "năm" are also "fourth"
#: and "year", "một" is also "a". A run must hold something unambiguous.
WEAK = {"tư", "năm", "một", "ba", "lẻ", "linh", "không"}


def _below_thousand(words: list[str]) -> int | None:
    """A number under 1000 from its words, or None if they do not form one."""
    if not words:
        return 0
    value = 0
    rest = list(words)
    if "trăm" in rest:
        at = rest.index("trăm")
        head = rest[:at]
        if len(head) != 1 or head[0] not in DIGITS:
            return None
        value = DIGITS[head[0]] * 100
        rest = rest[at + 1:]
        if rest == ["rưỡi"]:
            return value + 50
        if len(rest) == 1 and rest[0] in DIGITS and rest[0] not in ("linh", "lẻ"):
            # "hai trăm tư" is 240 in speech.
            return value + DIGITS[rest[0]] * 10
        if len(rest) == 2 and rest[0] in ("linh", "lẻ") and rest[1] in DIGITS:
            return value + DIGITS[rest[1]]
    if not rest:
        return value
    if rest[0] == "mười":
        units = rest[1:]
        if not units:
            return value + 10
        if len(units) == 1 and units[0] in DIGITS:
            return value + 10 + DIGITS[units[0]]
        return None
    if len(rest) >= 2 and rest[1] == "mươi" and rest[0] in DIGITS:
        tens = DIGITS[rest[0]] * 10
        units = rest[2:]
        if not units:
            return value + tens
        if len(units) == 1 and units[0] in DIGITS:
            return value + tens + DIGITS[units[0]]
        return None
    if len(rest) == 2 and all(w in DIGITS for w in rest):
        # "hai lăm" is 25, "bốn chín" 49.
        return value + DIGITS[rest[0]] * 10 + DIGITS[rest[1]]
    if len(rest) == 1 and rest[0] in DIGITS:
        return value + DIGITS[rest[0]]
    return None


def parse_number(words: list[str]) -> int | None:
    """A spoken number with scales: "bốn triệu tám" -> 4_800_000."""
    total = 0
    group: list[str] = []
    last_scale: int | None = None
    for word in words:
        if word in SCALES:
            scale = SCALES[word]
            chunk = _below_thousand(group)
            if chunk is None:
                return None
            total += (chunk or (1 if not group else 0)) * scale
            group = []
            last_scale = scale
        elif word == "rưỡi" and last_scale and not group:
            total += last_scale // 2
        else:
            group.append(word)
    if group:
        if last_scale and len(group) == 1 and group[0] in DIGITS:
            # A lone digit after a scale is that digit of the next place down:
            # "bốn triệu tám" is 4.8 million, "một củ hai" 1.2 million.
            total += DIGITS[group[0]] * last_scale // 10
        elif last_scale and "trăm" in group:
            chunk = _below_thousand(group)
            if chunk is None:
                return None
            total += chunk * (last_scale // 1000 if last_scale >= 1000 else 1)
        else:
            chunk = _below_thousand(group)
            if chunk is None:
                return None
            total += chunk
    return total


def _written(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _bare(token: str) -> str:
    return token.lower().strip(".,!?;:")


#: Words after which a weak number word ("ba", "năm") is a count, not a word.
UNITS = {"giờ", "h", "phút", "tháng", "tuổi", "ngày", "tuần", "mét", "m2", "m²", "người", "cái", "chiếc", "đôi",
         "size", "lần"}


def _runs(tokens: list[str]) -> list[tuple[int, int]]:
    """Index ranges of maximal runs of number words; "thứ hai" is a weekday, not a two."""
    runs, start = [], None
    for i, token in enumerate(tokens + [""]):
        weekday = start is None and i > 0 and _bare(tokens[i - 1]) == "thứ"
        if token and _bare(token) in NUMBER_WORDS and not weekday:
            start = i if start is None else start
            if token[-1] in ".,!?;:":
                # Punctuation closes the run after this word.
                runs.append((start, i + 1))
                start = None
        elif start is not None:
            runs.append((start, i))
            start = None
    return runs


#: Forms of a digit that only a counted number uses ("bốn mốt" is 41): never one of a phone number's digits.
COUNTED = {"mốt", "lăm", "nhăm"}


def _digit_string(words: list[str]) -> bool:
    return all(w in DIGITS for w in words) and not COUNTED & set(words)


#: Number words typed without diacritics, read only inside an amount of money (a run holding a scale):
#: "nam" alone is a year or the south, "nam trieu ba" is 5.300.000.
TONELESS = {"khong": "không", "mot": "một", "hai": "hai", "ba": "ba", "bon": "bốn", "tu": "tư", "nam": "năm",
            "lam": "lăm", "sau": "sáu", "bay": "bảy", "tam": "tám", "chin": "chín", "tram": "trăm",
            "linh": "linh", "le": "lẻ", "ruoi": "rưỡi", "nghin": "nghìn", "ngan": "ngàn", "trieu": "triệu",
            "tr": "tr", "k": "k", "cu": "củ", "ty": "tỷ", "ti": "tỉ", "cham": "chấm", "phay": "phẩy"}
TONELESS_SCALES = {"nghin", "ngan", "trieu", "tr", "k", "cu", "ty", "ti"}
TONELESS_DIGITS = {"mot", "hai", "ba", "bon", "tu", "nam", "sau", "bay", "tam", "chin"}


def _toneless(text: str) -> str:
    """Restore the diacritics of number words typed without them, only in a run that names a scale of money."""
    tokens = text.split(" ")
    i = 0
    while i < len(tokens):
        if _bare(tokens[i]) not in TONELESS and _bare(tokens[i]) != "muoi":
            i += 1
            continue
        j = i
        while j < len(tokens) and (_bare(tokens[j]) in TONELESS or _bare(tokens[j]) == "muoi"):
            j += 1
            if tokens[j - 1][-1:] in ".,!?;:":
                break
        run = [_bare(t) for t in tokens[i:j]]
        # A scale opening the run has no number to scale: "ngan sach" is ngân sách. Nor is "tam" before a digit
        # eight: "tam nam trieu" is tầm năm triệu (about five million), while "tam tram nghin" is 800.000.
        typed_number = i > 0 and bool(re.fullmatch(r"\d+(?:[.,]\d+)?", tokens[i - 1]))
        if (run[0] in TONELESS_SCALES and not typed_number) or (run[0] == "tam" and len(run) > 1 and run[1] in TONELESS_DIGITS):
            i += 1
            continue
        if TONELESS_SCALES & set(run) and set(run) - set(DIGITS) - set(SCALES) - {"mười", "mươi", "trăm", "rưỡi", "chấm", "phẩy"}:
            canonical: list[str] = []
            for k, word in enumerate(run):
                if word == "muoi":
                    value = "mươi" if canonical and canonical[-1] in DIGITS else "mười"
                elif word == "tu" and not (canonical and (canonical[-1] in SCALES or canonical[-1] in ("mươi", "mười", "trăm"))):
                    value = None  # "tu" opening a run is "từ" (from), not four.
                else:
                    value = TONELESS[word]
                if value is None:
                    canonical.append(word)
                    continue
                canonical.append(value)
                token = tokens[i + k]
                tokens[i + k] = value + token[len(token.rstrip(".,!?;:")):]
        i = max(j, i + 1)
    return " ".join(tokens)


_DECIMAL_WORDS = "chấm|phẩy"
_DIGIT_WORDS = "|".join(sorted(set(DIGITS) - {"linh", "lẻ"}, key=len, reverse=True))
_HEAD_WORDS = "|".join(sorted(set(DIGITS) | {"mười", "mươi", "trăm"}, key=len, reverse=True))
#: "một chấm năm triệu", "hai phẩy năm củ": a spoken decimal before a scale of money.
SPOKEN_DECIMAL = re.compile(
    rf"(?<!\w)((?:(?:{_HEAD_WORDS})\s+)*(?:{_HEAD_WORDS}))\s+({_DECIMAL_WORDS})\s+"
    rf"((?:(?:{_DIGIT_WORDS})\s+){{0,2}}(?:{_DIGIT_WORDS}))\s+(triệu|tr|củ|nghìn|ngàn|k|tỷ|tỉ)(?!\w)",
    re.IGNORECASE)


def _spoken_decimals(text: str) -> str:
    """Write a spoken decimal amount as digits, "1,5 triệu", which :func:`money_spans` reads; else leave it."""
    def replace(match: re.Match[str]) -> str:
        head = parse_number(match[1].lower().split())
        if head is None or head >= 1000:
            return match.group()
        tail = "".join(str(DIGITS[w]) for w in match[3].lower().split())
        return f"{head},{tail} {match[4]}"
    return SPOKEN_DECIMAL.sub(replace, text)


_DIGIT_NAMES = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
#: A typed digit read on in words: "5 trăm nghìn" is năm trăm nghìn, 500.000.
DIGIT_THEN_WORDS = re.compile(r"(?<![\w.,])([1-9])\s+(?=(?:trăm|mươi)(?!\w))", re.IGNORECASE)


def _spoken_numbers(text: str) -> str:
    text = _spoken_decimals(_toneless(text))
    text = DIGIT_THEN_WORDS.sub(lambda match: _DIGIT_NAMES[int(match[1])] + " ", text)
    tokens = text.split(" ")
    out: list[str] = []
    cursor = 0
    for start, end in _runs(tokens):
        words = [_bare(t) for t in tokens[start:end]]
        bare = _digit_string(words)
        # "không năm triệu" is a negation before a number, not a zero.
        while len(words) > 1 and words[0] == "không" and not bare:
            start += 1
            words = words[1:]
        # Nor is one after it: "bốn triệu tám không biết", "năm triệu hai không em" ask or negate.
        # A recogniser writes no question mark to end the run, so only a digit string keeps it.
        while len(words) > 1 and words[-1] == "không" and not (bare and len(words) >= 3):
            end -= 1
            words = words[:-1]
            bare = _digit_string(words)
        has_digit = any(w in DIGITS or w == "mười" for w in words)
        unit_follows = end < len(tokens) and _bare(tokens[end]) in UNITS
        if not has_digit or (all(w in WEAK for w in words) and len(words) < 3 and not unit_follows):
            continue
        code = start >= 2 and [_bare(t) for t in tokens[start - 2:start]] in (["ô", "đê"], ["o", "đê"], ["ô", "đe"])
        out.extend(tokens[cursor:start - 2 if code else start])
        trailing = tokens[end - 1][len(tokens[end - 1].rstrip(".,!?;:")):]
        if bare and len(words) >= 3:
            out.append(("OD" if code else "") + "".join(str(DIGITS[w]) for w in words) + trailing)
        else:
            value = parse_number(words)
            if value is None:
                out.extend(tokens[start - 2 if code else start:end])
            elif code:
                out.append(f"OD{value}{trailing}")
            else:
                money = any(w in SCALES for w in words)
                out.append((format_vnd(value) if money else str(value)) + trailing)
        cursor = end
    out.extend(tokens[cursor:])
    return " ".join(out)


# ── dates and times ───────────────────────────────────────────────────────

WEEKDAYS = {"thứ hai": 0, "thứ ba": 1, "thứ tư": 2, "thứ năm": 3, "thứ sáu": 4, "thứ bảy": 5, "chủ nhật": 6}
RELATIVE_DAYS = {"hôm nay": 0, "nay": 0, "ngày mai": 1, "mai": 1, "ngày kia": 2, "ngày mốt": 2, "mốt": 2}
#: "ngày 18", "ngày 18 tháng 10", "ngày 18/10/2026"; not "3 ngày 2 đêm" nor "ngày 2 lần" (twice a day).
_NUMBERED = (r"(?<!\d )ngày\s+\d{1,2}(?:\s*(?:tháng\s+|/)\d{1,2}(?:\s*(?:năm\s+|/)\d{4})?)?"
             r"(?!\s*(?:lần|bữa|cữ|viên|gói|ml|đêm)\b)(?![\d/])(?!\s*(?:tháng|năm)\s*\d)")
NUMBERED_DAY = re.compile(r"ngày\s+(\d{1,2})(?:\s*(?:tháng\s+|/)(\d{1,2})(?:\s*(?:năm\s+|/)(\d{4}))?)?", re.IGNORECASE)
_DAY = rf"thứ hai|thứ ba|thứ tư|thứ năm|thứ sáu|thứ bảy|chủ nhật|hôm nay|ngày mai|ngày kia|ngày mốt|{_NUMBERED}"
_PART = r"sáng|trưa|chiều|tối|đêm"
#: "tuần sau", "tuần tới", "tuần này", or "này" alone ("thứ bảy này"); "thứ bảy tới" alone is the coming one, as bare.
_WEEK = r"(?:\s+(?:tuần\s+(?:sau|tới|này)|này))"
DATE_PHRASE = re.compile(rf"\b({_DAY})({_WEEK})?\b", re.IGNORECASE)
#: "cuối tuần", "đầu tuần sau": two days, said as a span.
WEEK_PART = re.compile(r"\b(cuối|đầu)\s+tuần(?:\s+(sau|tới|này))?\b", re.IGNORECASE)
#: How far back a bare "ngày 10" may be and still be ambiguous: an order placed then, or next month's 10th.
RECENT_DAYS = 7
#: A time with its part of the day and day on either side: "tối mai 8 giờ",
#: "8 giờ tối mai", "chiều thứ bảy 3 giờ rưỡi", "tối nay lúc 8h30".
MOMENT = re.compile(
    rf"(?:\b(?P<part1>{_PART})\s+)?(?:\b(?P<day1>{_DAY}|mai|nay|mốt)(?P<week1>{_WEEK})?\s+)?(?:lúc\s+)?"
    rf"\b(?P<hour>\d{{1,2}})\s*(?:giờ|h)(?:\s*(?P<minute>\d{{1,2}}|rưỡi)\b)?"
    rf"(?:\s+(?P<part2>{_PART})\b)?(?:\s+(?P<day2>{_DAY}|mai|nay|mốt)\b(?P<week2>{_WEEK})?)?",
    re.IGNORECASE,
)
def _day(phrase: str, week: str | None, today: date) -> date | None:
    """The day a day phrase means, counted from *today*; None when a numbered day is no date or is ambiguous."""
    lower = re.sub(r"\s+", " ", phrase.lower())
    if lower in RELATIVE_DAYS:
        return today + timedelta(days=RELATIVE_DAYS[lower])
    if lower.startswith("ngày"):
        return _numbered(lower, today)
    weekday = WEEKDAYS[lower]
    if week and week.split()[-1] in ("sau", "tới"):
        return today + timedelta(days=7 - today.weekday() + weekday)
    if week and week.split()[-1] == "này":
        # "thứ bảy này" said on a Sunday is the coming Saturday, not yesterday.
        return today + timedelta(days=(weekday - today.weekday()) % 7)
    return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)


def _numbered(phrase: str, today: date) -> date | None:
    """ "ngày 18 tháng 10" as said; "ngày 18" alone is this month's when it is today or later, next month's when it
    passed more than :data:`RECENT_DAYS` ago, and None in between (a recent order's day as likely as next month's)."""
    match = NUMBERED_DAY.match(phrase)
    if match is None:
        return None
    day, month, year = int(match.group(1)), match.group(2), match.group(3)
    try:
        if month:
            return date(int(year) if year else today.year, int(month), day)
        if day >= today.day:
            return date(today.year, today.month, day)
    except ValueError:
        return None
    if today.day - day <= RECENT_DAYS:
        return None
    year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _label(day: date) -> str:
    """``thứ Bảy 17/10/2026``: a date with its weekday, so a Sunday reads as one."""
    return f"{DAY_NAMES[day.weekday()]} {day_label(day)}"


def _week_part(part: str, week: str | None, today: date) -> list[date]:
    """The days "cuối tuần" (Saturday and Sunday) or "đầu tuần" (Monday and Tuesday) mean, not before *today*."""
    first = 5 if part.lower() == "cuối" else 0
    monday = today - timedelta(days=today.weekday())
    this_week = [d for d in (monday + timedelta(days=first), monday + timedelta(days=first + 1)) if d >= today]
    next_week = [monday + timedelta(days=7 + first), monday + timedelta(days=8 + first)]
    if week and week.lower() in ("sau", "tới"):
        return next_week
    if week:  # "này"
        return this_week
    return this_week or next_week


def _inside_note(text: str, at: int) -> bool:
    """Whether *at* is inside a note this module already wrote, "(thứ Bảy 17/10/2026)": never annotated again."""
    return text.count("(", 0, at) > text.count(")", 0, at)


def _clock(hour: int, minute: str | None, part: str | None) -> tuple[int, int] | None:
    """24-hour time from what was said: "3 giờ rưỡi chiều" is 15:30."""
    minutes = 30 if (minute or "").lower() == "rưỡi" else int(minute or 0)
    part = (part or "").lower()
    if part in ("chiều", "tối") and hour < 12:
        hour += 12
    elif part == "đêm" and 6 <= hour < 12:
        hour += 12
    elif part == "trưa" and hour < 6:
        hour += 12
    if hour > 23 or minutes > 59:
        return None
    return hour, minutes


def _moments(text: str, now: datetime) -> tuple[str, list[tuple[int, int]]]:
    """Each time said, with the moment it means appended; and the spans consumed, for :func:`_dates`."""
    today = now.date()
    spans: list[tuple[int, int]] = []

    def replace(match: re.Match[str]) -> str:
        clock = _clock(int(match.group("hour")), match.group("minute"), match.group("part1") or match.group("part2"))
        if clock is None or _inside_note(text, match.start()):
            return match.group(0)
        phrase, week = (match.group("day1"), match.group("week1")) if match.group("day1") else (
            match.group("day2"), match.group("week2"))
        if not phrase and (re.match(r"\s+(?:cuối|đầu)\s+tuần\b", text[match.end():], re.IGNORECASE)
                           or re.search(r"(?:cuối|đầu)\s+tuần\s*$", text[:match.start()], re.IGNORECASE)):
            return match.group(0)  # "8 giờ tối cuối tuần": two days, no one moment; the span gets its days below
        day = _day(phrase, week, today) if phrase else today
        if day is None:
            return match.group(0)
        moment = datetime.combine(day, time(*clock), tzinfo=now.tzinfo)
        spans.append(match.span())
        return f"{match.group(0)} ({moment.isoformat(timespec='minutes')})"

    return MOMENT.sub(replace, text), spans


def _dates(text: str, now: datetime) -> str:
    """A day said without a time gets its date and weekday; one inside a moment already has it."""
    today = now.date()

    def replace(match: re.Match[str]) -> str:
        after = text[match.end():match.end() + 40]
        if re.match(r"[^()]*\(\d{4}-\d{2}-\d{2}T", after) or _inside_note(text, match.start()):
            return match.group(0)
        day = _day(match.group(1), match.group(2), today)
        return match.group(0) if day is None else f"{match.group(0)} ({_label(day)})"

    text = DATE_PHRASE.sub(replace, text)

    def span(match: re.Match[str]) -> str:
        if _inside_note(text, match.start()):
            return match.group(0)
        days = _week_part(match.group(1), match.group(2), today)
        return f"{match.group(0)} ({' – '.join(_label(d) for d in days)})" if days else match.group(0)

    return WEEK_PART.sub(span, text)


_DIGIT_AFTER = "|".join(sorted(set(DIGITS) - {"không", "linh", "lẻ", "mốt", "lăm", "nhăm", "tư"}, key=len, reverse=True))
#: "1 mét 6", "1 mét 72", "1 mét sáu": a height, written 1m6 / 1m72 (the size charts' way); "1 mét rưỡi" is 1m5.
_HEIGHT = re.compile(rf"(?<![\w.,])([12])\s+mét\s+(\d{{1,2}}|{_DIGIT_AFTER}|rưỡi)(?![\w.,]\w|\d)", re.IGNORECASE)
#: "60 ký", "55 cân", "70 kí lô", "3 kilô": a weight, written 60kg.
_WEIGHT = re.compile(r"(?<![\w.,])(\d{1,3})\s+(?:ký|kí|ki|cân|kg|kilo|kilô|ký lô|kí lô|ki lô)(?![a-zà-ỹ0-9])",
                     re.IGNORECASE)


def _measures(text: str) -> str:
    """A spoken height and weight, written as a size chart writes them: "1 mét 6" is 1m6, "60 ký" is 60kg.

    A length is written so only beside "cao" or a weight, the context :func:`_height` keeps out of money: "dây 1 mét 5"
    stays as said, never a "1m5" that reads as 1.500.000đ."""
    text = _WEIGHT.sub(lambda m: f"{m[1]}kg", text)

    def height(match: re.Match[str]) -> str:
        tail = match[2].lower()
        tail = "5" if tail == "rưỡi" else str(DIGITS[tail]) if tail in DIGITS else tail
        written = f"{match[1]}m{tail}"
        glued = _M_MILLION.fullmatch(written)
        context = text[:match.start()] + written + text[match.end():]
        moved = glued and _M_MILLION.match(context, match.start())
        return written if moved and _height(context, moved) else match.group()
    return _HEIGHT.sub(height, text)


def normalise(text: str, now: datetime) -> str:
    """Money, phone numbers, order codes, dates and times in *text*, spoken form to written."""
    written = _measures(_spoken_numbers(text))
    written, _ = _moments(written, now)
    return _dates(written, now)


def amounts(text: str) -> list[int]:
    """Every amount of money in *text*, written or spoken, in VND: what the guard checks."""
    return [span.value for span in money_spans(_spoken_numbers(text))]


# ── written money, read back ──────────────────────────────────────────────

_MILLION = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(triệu|trieu|tr|củ)(?![a-zà-ỹ])(?:\s*(\d{1,3})(?![\d.,]\d))?(\s*(?:rưỡi|ruoi)(?![a-zà-ỹ]))?", re.IGNORECASE)
_BILLION = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(tỷ|tỉ|ty)(?![a-zà-ỹ])", re.IGNORECASE)
#: What makes a grouped number a measure and not money: "công suất 1.400 W", "bình 1.500 ml".
_UNIT = re.compile(r"\s*(?:k?w|watt|ml|lít|lit|mah|kg|mm|cm|m[23²³]?|btu|vòng|rpm)(?![a-zà-ỹ0-9])", re.IGNORECASE)
_THOUSAND = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(k|nghìn|ngàn|nghin|ngan)(?![a-zà-ỹ])", re.IGNORECASE)
_GROUPED = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+)(?:\s*(đồng|dong|đ|vnđ|vnd|d)(?![a-zà-ỹ]))?", re.IGNORECASE)
_PLAIN = re.compile(r"(?<![\w.,])(\d{4,9})\s*(đồng|dong|đ|vnđ|vnd)(?![a-zà-ỹ])", re.IGNORECASE)
#: "1m2", "2m5": millions typed with m between the digits. "5m" alone stays a length.
_M_MILLION = re.compile(r"(?<![\w.,])(\d{1,3})m(\d{1,3})(?![\w.,]\w|\d)", re.IGNORECASE)
#: What says a "1m6" is a body's height, not 1.600.000đ: "cao 1m6", "1m6 nặng 60kg", "1m6 60 ký".
_HEIGHT_BEFORE = re.compile(r"\b(?:cao|chiều cao)\b[^.!?\d]{0,12}$", re.IGNORECASE)
_HEIGHT_AFTER = re.compile(r"^[^.!?]{0,20}?(?:\bnặng\b|\bcân nặng\b|\d+\s*(?:kg|ký|kí|cân|kilo)(?![a-zà-ỹ]))",
                           re.IGNORECASE)


def _height(text: str, match: re.Match[str]) -> bool:
    return (match.group(1) in ("1", "2") and len(match.group(2)) <= 2
            and bool(_HEIGHT_BEFORE.search(text[:match.start()]) or _HEIGHT_AFTER.search(text[match.end():])))


def _decimal(raw: str) -> float:
    return float(raw.replace(",", "."))


def money_spans(text: str) -> list[Span]:
    """Every amount of money written in *text*, in VND, without overlaps."""
    found: list[Span] = []

    def free(start: int, end: int) -> bool:
        return all(end <= s.start or start >= s.end for s in found)

    for match in _BILLION.finditer(text):
        found.append(Span(match.start(), match.end(), match.group(0), int(round(_decimal(match.group(1)) * 1_000_000_000))))
    for match in _MILLION.finditer(text):
        if not free(match.start(), match.end()):
            continue
        value = _decimal(match.group(1)) * 1_000_000
        tail = match.group(3)
        if tail and "." not in match.group(1) and "," not in match.group(1):
            value += int(tail) * 10 ** (6 - len(tail))
        elif match.group(4):
            value += 500_000
        found.append(Span(match.start(), match.end(), match.group(0), int(round(value))))
    for match in _M_MILLION.finditer(text):
        if free(match.start(), match.end()) and not _height(text, match):
            tail = match.group(2)
            found.append(Span(match.start(), match.end(), match.group(0),
                              int(match.group(1)) * 1_000_000 + int(tail) * 10 ** (6 - len(tail))))
    for match in _THOUSAND.finditer(text):
        if free(match.start(), match.end()):
            found.append(Span(match.start(), match.end(), match.group(0), int(round(_decimal(match.group(1)) * 1_000))))
    for match in _GROUPED.finditer(text):
        if free(match.start(), match.end()) and not (match.group(2) is None and _UNIT.match(text, match.end())):
            digits = re.sub(r"[.,]", "", match.group(1))
            value = int(digits)
            # 1.000 on its own is a thousand; a grouped number under 1.000 dong
            # is not money anyone quotes.
            if value >= 1_000:
                found.append(Span(match.start(), match.end(), match.group(0), value))
    for match in _PLAIN.finditer(text):
        if free(match.start(), match.end()):
            found.append(Span(match.start(), match.end(), match.group(0), int(match.group(1))))
    return sorted(found)


def format_vnd(value: int) -> str:
    """``5.200.000đ``, as the advisor writes a price."""
    return f"{_written(int(value))}đ"
