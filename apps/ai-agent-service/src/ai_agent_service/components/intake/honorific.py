"""How a customer the shop does not know yet calls themselves: anh, chị, cô, chú, bác.

A known customer is addressed as their profile says (``nodes._address_as``).
Someone new is "anh/chị" until they say which, and they usually do, in passing:
"chị muốn hỏi máy lọc nước", "anh cần đặt đơn", or by answering the agent's
one question about it ("Dạ cho em hỏi mình xưng hô là anh hay chị ạ?" -> "chị ạ").
The words they address the shop with do not count: in "chào chị" the customer
calls the assistant chị. "em" is not taken either: a customer who calls
themselves em is still addressed as anh/chị by the shop's staff.
"""

from __future__ import annotations

import re
import unicodedata

from .text import plain

#: The forms of address the shop uses, as written plain (no accents) -> as said.
FORMS = {"anh": "anh", "chi": "chị", "co": "cô", "chu": "chú", "bac": "bác"}
_FORM = r"(anh|chi|co|chu|bac)"

#: "tôi là chị Lan", "mình là anh Nam".
_IS = re.compile(rf"\b(?:toi|minh)\s+la\s+{_FORM}\b")
#: A sentence that opens with the form and what its speaker wants: "chị muốn hỏi máy lọc nước", "dạ anh cần đặt
#: đơn", "cô hỏi giá cái này". Not "chị ơi", "chào chị", "anh có bán…": those address the shop. Read with its
#: diacritics: without them "có cần" would be "cô" and "chỉ muốn" "chị".
_OPENS = re.compile(r"(?:^|[.!?]\s*)(?:(?:dạ|vâng|ừ|ờ|à)\s+)?(anh|chị|cô|chú|bác)\s+(?:đang\s+)?"
                    r"(?:muốn|cần|định|tính|hỏi|lấy|đặt|mua|tìm)(?!\w)")
#: The agent asked how to address the customer.
ASKED = re.compile(r"\b(anh hay chi|chi hay anh|xung ho|xin ten)\b")
#: The customer's answer to that question: little more than the form itself.
_ANSWER = re.compile(rf"^(?:da\s+|la\s+|goi\s+)?{_FORM}(?:\s+(?:a|nhe|nha|nhen|ne|day|do|ten\s+\w+))*\s*[.!]?$")


def self_reference(said: str | None, *, agent_asked: str | None = None) -> str | None:
    """The form of address *said* gives for its speaker, or None.

    *agent_asked* is the agent's previous reply: when it asked "anh hay chị",
    a bare "chị ạ" is the answer.
    """
    text = plain(said or "").strip()
    if not text:
        return None
    if agent_asked and ASKED.search(plain(agent_asked)):
        answer = _ANSWER.match(text)
        if answer:
            return FORMS[answer.group(1)]
    found = _IS.search(text)
    if found:
        return FORMS[found.group(1)]
    opens = _OPENS.search(unicodedata.normalize("NFC", said or "").strip().lower())
    return opens.group(1) if opens else None
