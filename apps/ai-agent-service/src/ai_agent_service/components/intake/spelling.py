"""A search query as the documents would write it: typos fixed and diacritics put back, from a closed vocabulary.

Customers type "chinh sach doi tra" and "bao hanhh"; the documents say "chính sách đổi trả" and "bảo hành".
Keyword search folds both sides and copes with the first, but the embedding model does not: on the organisers'
60 labelled questions (2026-12-12, hybrid retrieval), the same questions typed without diacritics abstained
wrongly on 38% of the answerable ones, because their cosine fell under θ, and with one letter wrong in a word
in three on 45%. Neither BM25 nor the loose catalogue search can match a word with a letter missing.

This module fixes the query, never the customer's words: what the advisor reads is unchanged, only what is
searched for. Everything is learned from a closed vocabulary (the passages and the questions written for them,
or the catalogue's names), so a word can only become a word the index holds, and no model is asked.

Three steps, each conservative:

1. **Telex left-overs**: "locj", "khoong", "ddieenj" are Vietnamese typed with the Telex keys but not composed;
   taking the keys out ("loc", "khong", "dien") is taken only when the result is a word of the vocabulary.
2. **Spelling**: a word the vocabulary does not hold, of at least :data:`MIN_LENGTH` letters, becomes the one
   vocabulary word at the smallest edit distance (1 under 8 letters, 2 from 8). Two words equally close is a
   guess, and a guess is not taken: the word stays as typed. Digits, codes and ``<TOKENS>`` are left alone.
3. **Diacritics**, only for a query typed without them (:func:`.text.unmarked`): each word gets the written
   form that fits its neighbours best, by the counts of words and word pairs in the vocabulary (a bigram model
   decoded with Viterbi). "may loc khong khi" is "máy lọc không khí"; "may qua" stays "may quá" if the texts
   say so. A word the vocabulary never wrote stays as typed.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterable, Mapping

from .text import fold, nfc, unmarked

#: Shorter words are left alone: at three letters nearly every word is one edit from another ("cho", "cha", "chi").
MIN_LENGTH = 4
#: From this many letters, two edits are allowed.
LONG_WORD = 8
#: Written forms kept for one folded word, the most frequent first.
MAX_FORMS = 6
#: Telex tone keys, typed after the word.
TONE_KEYS = "sfrxj"

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_TOKEN = re.compile(r"<[A-Z]+_\d+>")


@dataclass(frozen=True)
class Fixed:
    """A query fixed for search, and what was changed."""

    text: str
    #: Word as typed -> the word searched for, for the trace and for the advisor ("panasonc" -> "panasonic").
    spelling: Mapping[str, str] = field(default_factory=dict)
    #: Whether diacritics were put back.
    restored: bool = False

    @property
    def changed(self) -> bool:
        return bool(self.spelling) or self.restored


class QueryFixer:
    """The vocabulary of a set of texts, and what it can do to a query."""

    def __init__(self, texts: Iterable[str]) -> None:
        forms: dict[str, Counter[str]] = defaultdict(Counter)
        unigrams: Counter[str] = Counter()
        bigrams: Counter[tuple[str, str]] = Counter()
        for text in texts:
            words = [w.lower() for w in _WORD.findall(nfc(text))]
            for word in words:
                forms[fold(word)][word] += 1
                unigrams[word] += 1
            bigrams.update(zip(words, words[1:]))
        #: folded -> its written forms, most frequent first.
        self.forms: dict[str, tuple[str, ...]] = {
            folded: tuple(w for w, _ in counts.most_common(MAX_FORMS)) for folded, counts in forms.items()}
        self._unigrams = unigrams
        self._bigrams = bigrams
        self._total = sum(unigrams.values()) or 1
        self._following: Counter[str] = Counter()
        for (first, _), count in bigrams.items():
            self._following[first] += count
        self._deletes: dict[str, set[str]] = defaultdict(set)
        for folded in self.forms:
            if len(folded) >= MIN_LENGTH - 1:
                for variant in _deletes(folded, 2 if len(folded) >= LONG_WORD - 1 else 1):
                    self._deletes[variant].add(folded)

    def __contains__(self, word: str) -> bool:
        return fold(word.lower()) in self.forms

    # ── 1 and 2: one word ──────────────────────────────────────────────────

    def correct(self, word: str) -> str | None:
        """The vocabulary word *word* was meant to be (folded), or None when it is one already or no guess is safe."""
        folded = fold(word.lower())
        if folded in self.forms or not folded.isalpha():
            return None
        untyped = telex(folded)
        if untyped != folded and untyped in self.forms:
            return untyped
        if len(folded) < MIN_LENGTH:
            return None
        limit = 2 if len(folded) >= LONG_WORD else 1
        candidates: set[str] = set()
        for variant in _deletes(folded, limit):
            candidates |= self._deletes.get(variant, set())
        best, found = limit + 1, []
        for candidate in candidates:
            distance = _distance(folded, candidate, limit)
            if distance > limit:
                continue
            if distance < best:
                best, found = distance, [candidate]
            elif distance == best:
                found.append(candidate)
        return found[0] if len(found) == 1 else None

    # ── 3: diacritics ──────────────────────────────────────────────────────

    def restore(self, words: list[str], *, all_words: bool = True) -> list[str]:
        """*words* (lower case) with the written forms that fit together best; unknown words as they are.

        With *all_words* false (a query typed with diacritics, a few left out), only a word the vocabulary never
        writes as typed gets a form: "chính sach" -> "chính sách", while "con" stays "con" (also a word).
        """
        options = [self._options(w, all_words) for w in words]
        if not options:
            return []
        scores = [{form: self._start(form) for form in options[0]}]
        back: list[dict[str, str]] = [{}]
        for i in range(1, len(options)):
            column, pointers = {}, {}
            for form in options[i]:
                previous, score = max(((p, s + self._next(p, form)) for p, s in scores[-1].items()),
                                      key=lambda pair: pair[1])
                column[form], pointers[form] = score, previous
            scores.append(column)
            back.append(pointers)
        form = max(scores[-1], key=scores[-1].get)
        out = [form]
        for i in range(len(options) - 1, 0, -1):
            form = back[i][form]
            out.append(form)
        return out[::-1]

    def _options(self, word: str, all_words: bool) -> tuple[str, ...]:
        if word != fold(word):
            return (word,)
        forms = self.forms.get(word, (word,))
        return forms if all_words or word not in forms else (word,)

    def _start(self, form: str) -> float:
        return math.log((self._unigrams.get(form, 0) + 0.1) / self._total)

    def _next(self, previous: str, form: str) -> float:
        """log P(form | previous), the pair's count interpolated with the word's own frequency (Witten-Bell)."""
        seen = self._following.get(previous, 0)
        pair = self._bigrams.get((previous, form), 0)
        single = (self._unigrams.get(form, 0) + 0.1) / self._total
        weight = 1.0 / (1.0 + seen) if seen else 1.0
        return math.log((1 - weight) * (pair / seen if seen else 0.0) + weight * single)

    # ── the query ──────────────────────────────────────────────────────────

    def fix(self, query: str) -> Fixed:
        """*query* with typos fixed and, when it was typed without diacritics, the diacritics put back."""
        text = nfc(query)
        protected = {m.span() for m in _TOKEN.finditer(text)}
        spans = [m for m in _WORD.finditer(text)
                 if not any(start <= m.start() < end for start, end in protected)
                 and not _touches_digit(text, m.start(), m.end())]
        meant = [self.correct(match.group(0)) for match in spans]
        words = [m or match.group(0).lower() for match, m in zip(spans, meant)]
        new = self.restore(words, all_words=unmarked(text)) if spans else words
        restored = new != words
        words = new
        if not any(meant) and not restored:
            return Fixed(query)
        spelling = {match.group(0): word for match, m, word in zip(spans, meant, words) if m is not None}
        pieces, last = [], 0
        for match, word in zip(spans, words):
            pieces.append(text[last:match.start()])
            pieces.append(word if word != match.group(0).lower() else match.group(0))
            last = match.end()
        pieces.append(text[last:])
        return Fixed("".join(pieces), spelling, restored)


def telex(folded: str) -> str:
    """*folded* with Telex keys taken out: "locj" -> "loc", "khoong" -> "khong", "dduowcj" -> "duoc"."""
    word = folded
    if len(word) > 2 and word[-1] in TONE_KEYS and any(v in word[:-1] for v in "aeiouy"):
        word = word[:-1]
    word = word.replace("dd", "d")
    word = re.sub(r"([aeo])\1", r"\1", word)
    word = re.sub(r"(?<=[aou])w", "", word)
    return word


def _touches_digit(text: str, start: int, end: int) -> bool:
    """A word glued to a digit ("249k", "AX40", "4L") is a code or an amount, never a typo."""
    return (start > 0 and text[start - 1].isdigit()) or (end < len(text) and text[end].isdigit())


def _deletes(word: str, depth: int) -> set[str]:
    """*word* and every string made from it by deleting up to *depth* letters."""
    found, frontier = {word}, {word}
    for _ in range(depth):
        frontier = {w[:i] + w[i + 1:] for w in frontier for i in range(len(w))} - found
        found |= frontier
    return found


def _distance(a: str, b: str, limit: int) -> int:
    """Optimal string alignment distance (Damerau-Levenshtein, adjacent swaps count one), or limit + 1 past it."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    previous2: list[int] = []
    previous = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        current = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                current[j] = min(current[j], previous2[j - 2] + 1)
        if min(current) > limit:
            return limit + 1
        previous2, previous = previous, current
    return previous[-1]
