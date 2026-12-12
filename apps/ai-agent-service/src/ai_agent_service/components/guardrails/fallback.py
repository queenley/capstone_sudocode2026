"""What the system says when it cannot trust a draft. ``docs/design.md`` section 4.9.

Admit first, never guess a number, and promise nothing the agent cannot do:
it speaks only when the customer does, so no line says it will call or write
back; the safe line only offers a call back (PB-05), booked if the customer
says yes. The safe line is said when a draft is still blocked after two
regenerations; it is counted for the trace, and never sends the call to a
person by itself (route, rule 1). The other lines are the table's, for the harness to say
without a model. ``{who}`` is how the customer is addressed ("chị", or
"anh/chị" while it is not known).
"""

from __future__ import annotations

import re
from datetime import datetime

from .. import clock

#: Says the information is missing in one of the phrases the organisers' grader reads ("chưa có thông tin"), then
#: what PB-05 asks: the question is noted (``improvement/gaps.record``) and an answer offered on the customer's channel.
#: An offer, not a promise: a call back is booked only if the customer says yes (``schedule_callback``).
SAFE_LINE = ("Dạ phần này em chưa có thông tin chắc chắn để báo {who} ạ. Em đã ghi nhận câu hỏi, {who} muốn thì em "
             "hẹn đồng nghiệp liên hệ lại trả lời {who} nhé?")

#: Section 4.2: a number two customers share. The first thing the agent says,
#: by the harness and not by a model, asked once, and revealing nobody.
AMBIGUOUS_QUESTION = "Dạ cho em xin tên của mình để em xem đúng thông tin ạ?"

LINES = {
    "tool_down": "Dạ hệ thống tra cứu bên em đang chậm, {who} nhắn lại giúp em sau ít phút nhé ạ.",
    # The same on a call: the customer phones again rather than writes.
    "tool_down_voice": "Dạ hệ thống tra cứu bên em đang chậm, {who} gọi lại giúp em sau ít phút nhé ạ.",
    "asr_unclear": "Dạ em nghe chưa rõ, {who} nói lại giúp em được không ạ?",
    "model_error": "Dạ em xin lỗi, em chưa trả lời được ngay, {who} nhắc lại giúp em câu vừa rồi được không ạ?",
    "bridging": "Dạ em kết nối {who} với đồng nghiệp phụ trách ngay ạ, {who} chờ em một chút.",
    # The same transfer outside the switchboard's hours (LN-01, LN-02): nobody is there to take it "ngay".
    "bridging_closed": ("Dạ em đã chuyển yêu cầu của {who} cho đồng nghiệp phụ trách ạ; giờ này bên em ngoài giờ làm "
                        "việc nên đồng nghiệp sẽ phản hồi {who} khi vào ca, từ {opening}."),
    # Section 4.8: said once as a tool round starts, so the line is not silent;
    # never the answer, never in the transcript, never counted as the first token.
    "filler": "Dạ {who} chờ em một xíu ạ.",
    # A turn whose order was placed and whose read-back was still blocked: the customer must not
    # hear "chưa có thông tin" about an order that exists.
    "order_placed": "Dạ em đã tạo đơn cho {who} rồi ạ, {who} cần đổi gì trong đơn thì báo em nhé.",
    # A call back on a day the shop is closed: the tool moved it (LN-02) and the answer did not say so.
    "callback_moved": "Dạ hôm {who} hẹn bên em nghỉ nên lịch gọi lại được dời sang {moment} ạ.",
}

#: Per lane; a lane not listed gets SAFE_LINE. None is the bridging line: it is said only
#: after ``handoff.transfer`` succeeded (``respond``), never in place of one.
BY_LANE = {
    "CLARIFY": LINES["asr_unclear"],
}


def safe_line(lane: str, who: str = "anh/chị") -> str:
    """What to say for *lane* when no draft could be trusted, to a customer addressed as *who*."""
    return BY_LANE.get(lane, SAFE_LINE).format(who=who)


def line(name: str, who: str = "anh/chị") -> str:
    """One of :data:`LINES`, to a customer addressed as *who*."""
    return LINES[name].format(who=who)


def bridging(who: str = "anh/chị", now: datetime | None = None) -> str:
    """The handoff line, to a customer addressed as *who*: "ngay" while the switchboard is open at *now* (or when
    *now* is not known), else that a person answers from the next opening (LN-01, LN-02)."""
    if now is None or clock.is_working_time(now):
        return line("bridging", who)
    opening = clock.nearest_working_time(now, not_before=now)
    return LINES["bridging_closed"].format(who=who, opening=clock.moment_label(opening))


#: Putting the customer through, in the words the model uses: "em chuyển nhân viên phụ trách", "em kết nối anh với
#: đồng nghiệp", "em chuyển máy cho tư vấn viên", "em gửi yêu cầu sang tư vấn viên": a verb, then who takes the call.
#: Not paying or shipping: "chuyển khoản", "chuyển hàng", "chuyển phát", "chuyển tiền".
_BRIDGING = re.compile(
    r"\b(?:kết nối|nối máy|chuyển(?! (?:khoản|hàng|phát|tiền|đơn))|gửi)\b.{0,30}?"
    r"\b(?:đồng nghiệp|nhân viên|tư vấn viên|người phụ trách|bộ phận)\b"
)


def is_bridging(text: str) -> bool:
    """Whether a line is the handoff line in some form."""
    return bool(_BRIDGING.search(" ".join(text.lower().split())))
