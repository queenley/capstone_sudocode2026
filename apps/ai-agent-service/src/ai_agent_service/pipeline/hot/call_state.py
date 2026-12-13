"""The call's working state: written by code each turn, read by the advisor at the end of its prompt.

A summary of old turns is a model's reading and arrives only once a call is long. This is what must never be lost at
any length: what the customer said they need, the product last quoted, and the question they are answering. Only the
customer's words go in, tokenised, by the same rules ``MemoryAgent`` falls back on.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from ...agents.memory import rules_from_words
from ...components.memory import brief

#: Slots the customer states and the agent must not ask again in this call.
KEPT = ("room_area_m2", "has_children", "child_age_months", "budget_vnd", "quantity", "size", "color", "payment",
        "delivery_area", "blocker", "preferred_channel")
#: The reply's last sentence, when it is a question.
LAST_QUESTION = re.compile(r"([^.!?\n]*\?)\s*$")


def heard(said: str, facts: Mapping[str, Any] | None) -> dict[str, Any]:
    """*facts* with what this turn's words state, newest word winning."""
    found = rules_from_words([{"speaker": "customer", "text": said, "turn": 1}])
    return {**(facts or {}), **{c.slot: c.value for c in found if c.slot in KEPT}}


def open_question(reply: str | None) -> str | None:
    match = LAST_QUESTION.search(reply or "")
    return match.group(1).strip() if match else None


def lines(facts: Mapping[str, Any] | None, quotes: Mapping[str, int] | None, reply: str | None) -> tuple[str, ...]:
    """The state in the advisor's language, nothing for what is not known."""
    out = []
    if facts:
        said = "; ".join(brief.spoken(name, facts[name]) for name in KEPT if name in facts)
        out.append(f"Khách đã nói trong cuộc này (không hỏi lại): {said}.")
    if quotes:
        out.append(f"Sản phẩm vừa báo giá: {list(quotes)[-1]}.")
    question = open_question(reply)
    if question:
        out.append(f"Em đang chờ khách trả lời: {question}")
    return tuple(out)


#: The customer's words for wanting to buy, read with diacritics ("mùa" is not "mua", "đạt" is not "đặt"); written without
#: them, only phrases that cannot be anything else ("dat hang", "chot don").
WANTS = re.compile(r"(?<!\w)(đặt|mua|chốt|lên đơn|lấy (cái|máy|mẫu|chiếc|bộ) (này|đó|đấy|nhé|luôn))(?!\w)")
WANTS_PLAIN = re.compile(r"\b(dat hang|dat don|dat cho|chot don|len don|mua luon)\b")


#: Words of a Vietnamese address, written plain: an address the rules above did not read still says where it is.
PLACE_WORDS = re.compile(r"\b(quan|huyen|phuong|xa|thi xa|thi tran|thanh pho|tp|tinh|hcm|sai gon|ha noi|da nang|"
                         r"can tho|hai phong|duong|so nha|to \d+|ap|khu pho|kp)\b")


def order_step(*, wanted: bool, sku: str | None, has_phone: bool, has_address: bool | None, payment: str | None,
               needs_payment: bool, placed: bool, awaiting_yes: bool) -> str | None:
    """The order's next step, said to the advisor every turn once the customer wants to buy (2026-12-13: an address
    and "chuyển khoản" were answered with "em đã ghi nhận…" and nothing more; the order waited for the customer to
    ask "giờ tôi phải làm gì"). None when nothing is wanted, the order is placed, or the read-back awaits a yes.

    *has_address* None: the rules cannot tell (an address they do not read); the advisor decides from the call, and
    is never told an address is missing that the customer may have given."""
    if not wanted or placed or awaiting_yes or not sku:
        return None
    missing = [what for what, have in (("số điện thoại", has_phone),
                                       ("cách thanh toán (COD hay chuyển khoản)", payment or not needs_payment)) if not have]
    if has_address is False:
        missing.insert(1, "địa chỉ nhận (quận/huyện, tỉnh/thành)")
    elif has_address is None and missing:
        missing.insert(1, "địa chỉ nhận nếu khách chưa nói")
    if missing:
        return (f"Đơn {sku}: khách đã muốn đặt, còn thiếu {', '.join(missing)}. Câu trả lời này phải hỏi gộp đúng "
                "những thứ còn thiếu; không chỉ xác nhận lại rồi dừng.")
    paid = f", thanh toán {payment}" if payment else ""
    if has_address is None:
        return (f"Đơn {sku}: đã có số điện thoại{paid}. Khách đã nói địa chỉ nhận trong cuộc thì lượt này gọi "
                "order_create ngay với địa chỉ đó (hệ thống tự đọc lại đơn); chưa nói thì hỏi địa chỉ trong câu này. "
                "Không trả lời \"em đã ghi nhận\" rồi dừng.")
    return (f"Đơn {sku}: đã đủ số điện thoại, địa chỉ{paid}. Lượt này gọi order_create ngay (hệ thống tự đọc lại "
            "đơn); không trả lời \"em đã ghi nhận\" mà chưa gọi order_create.")
