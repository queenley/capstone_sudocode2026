"""AdvisorAgent: drafts what the shop says on one turn. ``docs/design.md`` section 4.4.

A ReAct loop, ``langchain.agents.create_agent``: a model node calls the
lane's tools, a tool node runs them, until the model answers without a tool
call, at most twenty tool calls and eight model calls a turn (an order of
several items needs a quote, a stock check and an order each). The model
comes from config through :class:`~src.agents.base.BaseAgent`; the tools from
MCP under the ``advisor`` role. The knowledge base is not one of them: the
harness retrieves the turn's passages before the advisor runs (section 4.2)
and they arrive in the context.

**Stateless** (principle 2). The agent holds no checkpointer and nothing
between calls: the hot graph hands it a slice of its state (section 3.2) as
:class:`AgentContext` and the recent turns as messages, and gets back a
draft and the tool results. Its ReAct messages live only inside one call.
The conversation itself is the hot graph's ``messages``, checkpointed there
and nowhere else, so there are never two copies of a call to keep in step.

Around the loop, as middleware:

- the context prompt, assembled in section 4.4's order and cut from the
  bottom (:mod:`~src.components.context.budget`);
- one retry of a failed model call, a cap on model calls and on tool calls;
- the lane's tools only (``config/lanes.yaml``);
- **the guardrail before act**: a write tool's arguments are checked before
  it runs, and a Handoff Brief is completed from what the harness knows
  (:mod:`~src.components.guardrails.actions`);
- the tool guard: timeout, retry, circuit breaker, the day of the call and
  the customer's phone filled in, internal fields removed.

**Output** is plain text marking the brief lines it used, ``[B3]``; the
harness strips the marks before anyone reads the reply and keeps them for
tracing (section 5.5). Plain text rather than a structured object so the
same reply can later be streamed sentence by sentence (Appendix E).
"""

from __future__ import annotations

import json
import re
import logging
import os
import time
from datetime import timedelta
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, AsyncIterator, Awaitable, Callable, Literal, Mapping, Sequence

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelRetryMiddleware,
    ToolCallLimitMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain.tools import ToolRuntime, tool
from langchain_core.tools import BaseTool

from ..components import clock
from ..components.context.budget import Section, assemble
from ..components.guardrails import actions, purchase
from ..components.intake.text import plain
from ..components.memory.brief import BriefLine
from ..components.intake import commerce, pii
from ..components.intake.itn import format_vnd
from ..config.config_manager import get_lanes, load_prompt, load_prompt_yaml
from ..llm import tracing
from ..observability import stopwatch
from ..llm.callback_handler import text_of
from ..mcp.client import dotted
from ..components.context import skills as skill_book
from ..mcp.tools import (ChainLookupMiddleware, LaneToolsMiddleware, StrictToolsMiddleware, ToolGuardMiddleware, CHAINED,
                         SPLIT, envelope_of, parse_envelope, order_arguments, order_split_cod, without_nulls)
from langchain.agents.middleware.types import ToolCallRequest
from .base import BaseAgent

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AgentContext:
    """The advisor's slice of the state for one turn (section 3.2).

    Runtime context, not graph state: LangGraph hands it to middleware as
    ``runtime.context`` and never writes it to a checkpoint, which is why the
    customer's raw phone number may travel here, for the tool guard to fill
    in, and nowhere else the model can read.
    """

    call_id: str
    customer_id: str | None = None
    #: The platform customer the web conversation belongs to (logged in or verified), for the
    #: ``account_*`` tools; filled in by the harness, never shown to the model.
    account_id: str | None = None
    #: How to address the customer, when the tier allows knowing it: "chị Hoa".
    address_as: str | None = None
    tier: str = "UNKNOWN"
    lane: str = "NEW"
    mode: str = "speak"
    phase: str = "turn"
    channel: str = "web"
    now: datetime | None = None
    #: The ``on`` argument of every tool: the day of the call.
    on: str | None = None
    #: Brief lines the tier allows the model to see.
    brief_lines: tuple[BriefLine, ...] = ()
    #: Never cut, always first.
    warnings: tuple[str, ...] = ()
    must_not_ask: tuple[str, ...] = ()
    working_summary: str | None = None
    #: The call's working state, the last thing the model reads (``pipeline.hot.call_state``).
    call_state: tuple[str, ...] = ()
    #: Why the previous draft of this turn was blocked, for a regeneration.
    block_reasons: tuple[str, ...] = ()
    #: The sentences of this answer the customer already heard when a later one was blocked:
    #: the regeneration goes on from them instead of starting over.
    already_said: tuple[str, ...] = ()
    #: Tool results already gathered this turn, so a regeneration need not ask again.
    tool_results: tuple[dict[str, Any], ...] = ()
    #: Today's price per sku from every quote in this call, for the order check.
    quotes: Mapping[str, int] = field(default_factory=dict)
    #: Orders of more than one unit priced this call: units key to ``[[sku, unit price], ...]`` (``pricing.quote_order``).
    order_quotes: Mapping[str, Any] = field(default_factory=dict)
    known_orders: frozenset[str] = frozenset()
    #: Order lines created earlier in this call (``actions.placed_lines``): the COD limit is on the whole order.
    placed_lines: tuple[Mapping[str, Any], ...] = ()
    #: The customer's phone, raw. Filled into tools by the harness; never shown to the model.
    customer_phone: str | None = None
    shared_phone: bool = False
    vault: pii.Vault = field(default_factory=pii.Vault, repr=False, compare=False)
    #: This call's address tokens and the addresses behind them, raw, the
    #: latest last: filled into the tools that take an address (section 4.4).
    addresses: Mapping[str, str] = field(default_factory=dict)
    #: What the harness fills into a Handoff Brief.
    handoff_defaults: Mapping[str, Any] = field(default_factory=dict)
    switches: Mapping[str, Any] = field(default_factory=dict)
    #: This turn, for the idempotency key of a write tool (section 6.1).
    turn_id: str | None = None
    #: The turn's passages from the knowledge base, already filtered by the
    #: harness: a restricted one carries no text, one not in force never arrives.
    knowledge: tuple[Mapping[str, Any], ...] = ()
    #: What the search found when no passage is shown: that none was relevant.
    knowledge_note: str | None = None
    #: What ``route`` adds to the lane's instruction (PB-10, PB-11, a spoken channel).
    notes: tuple[str, ...] = ()
    #: Why the lane is CONFIRM_IDENTITY: "probable" (a shared number's question is the harness's own).
    confirm_reason: str | None = None
    #: Product codes this call may order, from the brief; codes in this
    #: turn's tool results are added by the before-write check itself.
    trusted_skus: frozenset[str] = frozenset()
    #: The turn's flags from intake (a request for a person, a complaint, ...).
    flags: Mapping[str, Any] = field(default_factory=dict)
    #: The products tools showed earlier in this call: ``{sku, name, price_vnd}``.
    seen_products: tuple[Mapping[str, Any], ...] = ()
    #: The latest result per tool and subject from earlier turns: what need not be asked again.
    earlier_results: tuple[Mapping[str, Any], ...] = ()
    #: ``(sku, unit price, qty)`` of the basket being chosen, when all of it is quoted.
    basket_lines: tuple[tuple[str, int, int], ...] = ()
    #: The orders earlier turns of this call created: ``{order_id, sku}``.
    created_orders: tuple[Mapping[str, Any], ...] = ()
    #: The changes ``order_update`` made in earlier turns of this call: ``{order_id, action, new_variant_sku}``.
    updated_orders: tuple[Mapping[str, Any], ...] = ()
    #: How an unknown customer calls themselves, and whether the agent asked.
    self_called: str | None = None
    #: How the customer said they pay, this call ("COD", "bank"), from the call's facts; None until they say.
    payment_said: str | None = None
    honorific_asked: bool = False
    #: The customer's words this turn and the agent's last reply, tokenised:
    #: what the before-write checks read (a deletion needs both).
    customer_said: str | None = None
    last_agent_said: str | None = None
    deletion_asked: bool | None = None
    pending_purchase: Mapping[str, Any] | None = None
    #: The last few messages, ``(speaker, text)`` tokenised: what the PolicyAgent reads when an action
    #: depends on what the customer means (a transfer, a deletion, one more order).
    recent: tuple[tuple[str, str], ...] = ()
    #: ``PolicyAgent.judge``: what the customer means for one action, None without an answer.
    #: Why a tool with an effect must wait: the flags of what was just said (``pipeline/hot/review.py``).
    review_flags: Callable[[], Awaitable[list[str]]] | None = field(default=None, repr=False, compare=False)
    #: This turn's agreement to an order: the authorized draft, and the read-back still to be said.
    consent: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)
    #: The skills loaded for the task on: ``load_skill`` adds to it, the next model call reads it.
    skills: list[str] = field(default_factory=list, repr=False, compare=False)
    judge: Callable[[str, Mapping[str, Any]], Awaitable[bool | None]] | None = field(default=None, repr=False,
                                                                                       compare=False)


@dataclass
class Draft:
    """One run's result: the text, what the tools said, and what it cost."""

    text: str
    tool_results: list[dict[str, Any]]
    model: str | None
    model_calls: int
    seconds: float


class AdvisorFailure(RuntimeError):
    """A failed model must not erase tools that already executed."""

    def __init__(self, error: Exception, partial: Draft) -> None:
        super().__init__(type(error).__name__)
        self.error = error
        self.partial = partial


@dataclass(frozen=True)
class AdvisorEvent:
    """One thing a streamed run produced: a chunk of the answer, a tool round starting, its results, or the end."""

    kind: Literal["text", "tool_started", "tools", "done"]
    text: str = ""
    draft: Draft | None = None
    #: For ``tools``: every tool call of the run so far, as :attr:`Draft.tool_results` lists them.
    results: tuple[dict[str, Any], ...] = ()


#: Section 4.4, "Luật làm đúng từ đầu": every rule the organisers' documents
#: and grader make knowable is in the first release (principle 8), each
#: also enforced in code where code can (the guard, the before-write check).
#: The codes in brackets are the policy sections the rule comes from.
HARD_RULES = load_prompt("advisor/rules.md")

#: The lane notes, the identity question, the opening and the channel notes.
_NOTES = load_prompt_yaml("advisor/notes.yaml")
LANE_NOTES: dict[str, str] = _NOTES["lanes"]

#: CONFIRM_IDENTITY by its reason (section 4.2): one question, nothing private before it is answered.
#: A shared number has no note: its question is the harness's fixed line, and no model is called.
CONFIRM_NOTES: dict[str, str] = _NOTES["confirm_identity"]

#: Whether the customer has a Call Brief -> the opening line's instruction.
OPENING = {True: _NOTES["opening"]["with_brief"], False: _NOTES["opening"]["without_brief"]}

COPILOT_NOTE = _NOTES["copilot"]

# A message is read: an amount the customer may compare or copy is written in figures.
CHAT_NOTE = _NOTES["chat"]

# The website's chat opens with its own greeting (apps/web ChatWidget ``greeting``): the first answer does not greet again.
WEB_GREETED_NOTE = _NOTES["web_greeted"]

# A phone call is listened to, not read: a long answer is one the caller talks
# over, and on a laptop's speakers the echo canceller then swallows them.
SPOKEN_NOTE = _NOTES["spoken"]


#: Passages shown to the model per turn (section 4.2: five retrieved, three allowed in).
KNOWLEDGE_SHOWN = 3
#: Passages read on earlier turns of the call that stay shown, the latest first.
EARLIER_SHOWN = 3


def lane_instruction(context: AgentContext) -> str:
    """The lane's instruction with the notes ``route`` and the channel add."""
    if context.lane == "CONFIRM_IDENTITY":
        text = CONFIRM_NOTES.get(context.confirm_reason or "probable", CONFIRM_NOTES["probable"])
    else:
        text = LANE_NOTES.get(context.lane, "").format(must_not_ask=", ".join(context.must_not_ask) or "không có")
    extra = list(context.notes)
    if context.mode == "copilot":
        extra.append(COPILOT_NOTE)
    if context.channel == "hotline":
        extra.append(SPOKEN_NOTE)
    else:
        extra.append(CHAT_NOTE)
    if (context.channel == "web" and context.phase == "turn" and context.mode != "copilot"
            and not (context.last_agent_said or "").strip()):
        # The first message of a web chat: the widget greeted. A browser call opens with its own turn, so it is said.
        extra.append(WEB_GREETED_NOTE)
    return "\n".join([text, *extra]).strip()


def system_prompt(context: AgentContext, *, max_tokens: int = 3000) -> tuple[str, tuple[str, ...]]:
    """The whole system prompt as one text, and the sections that were cut: for a provider that takes one message."""
    static, turn, cut = prompt_parts(context, max_tokens=max_tokens)
    return "\n\n".join(part for part in (static, turn) if part), cut


def prompt_parts(context: AgentContext, *, max_tokens: int = 3000) -> tuple[str, str, tuple[str, ...]]:
    """What never changes, what this turn adds, and the sections that were cut.

    The first part is the rules and the skills. The second, in section 4.4's order: the day, warnings, the lane, the
    products and orders of the call, the brief lines the tier allows, the summary of older turns (the last four
    travel as messages), the turn's knowledge passages, the playbook entries of the situation, results of earlier
    turns, tool results already gathered (a regeneration), why the previous draft was blocked. Required evidence
    survives the soft budget, which applies to the second part; optional sections are admitted in priority order.
    """
    inline = not skill_book.on_demand()
    offered = context.lane in ("CONTINUITY", "NEW")
    static = "\n\n".join(part for part in (HARD_RULES, skill_book.section(context.skills, offered=offered) if inline else "") if part)
    brief = "\n".join(f"{line.id}. {line.text}" for line in context.brief_lines)
    policy, playbook = shown_passages(context.knowledge)
    sections = [
        Section("skills", "" if inline else skill_book.section(context.skills, offered=offered)),
        Section("today", _today(context)),
        Section("warnings", "\n".join(f"CẢNH BÁO: {w}" for w in context.warnings)),
        Section("lane", (
            # Without the day, "tối mai" has no date and the model invents a year.
            (f"Bây giờ là {clock.moment_label(context.now)}; tính ngày giờ khách nói (mai, thứ Bảy) từ đây.\n" if context.now else "")
            + f"Lane: {context.lane}. Mức xác minh danh tính: {context.tier}. Kênh: {context.channel}."
            + (f" Hồ sơ đứng tên: {context.address_as}." if context.address_as else _address_note(context))
            + ("" if context.customer_phone else NO_PHONE_NOTE)
            + (PAYMENT_ASK_NOTE if asks_payment() else PAYMENT_COD_NOTE)
            + f"\n{lane_instruction(context)}"
        ).strip()),
        Section("products", _products_block(context.seen_products)),
        Section("earlier", _earlier_block(context.earlier_results)),
        Section("basket", _basket_block(context.basket_lines)),
        Section("orders", _orders_block(context.created_orders, context.updated_orders)),
        Section("brief", f"Call Brief:\n{brief}" if brief else ""),
        Section("summary", f"Tóm tắt các lượt trước:\n{context.working_summary}" if context.working_summary else ""),
        Section("knowledge", "\n".join(x for x in (_knowledge_block("Tài liệu liên quan", policy),
                                                    context.knowledge_note) if x)),
        Section("playbook", _knowledge_block("Kinh nghiệm xử lý đã được duyệt", playbook)),
        Section("tool_results", _tool_block(context.tool_results)),
        Section("opening", OPENING[bool(context.brief_lines)] if context.phase == "opening" else ""),
        Section("blocked", _blocked_block(context)),
        Section("call_state", _state_block(context)),
    ]
    pack = assemble(sections, max_tokens=max_tokens)
    return static, pack.text, pack.cut


def _state_block(context: AgentContext) -> str:
    """The call's state, then the request: what the answer has to be about."""
    parts = []
    if context.call_state:
        parts.append("Trạng thái cuộc:\n" + "\n".join(f"- {line}" for line in context.call_state))
    if context.customer_said and context.lane in ("CONTINUITY", "NEW"):
        parts.append(f'Yêu cầu hiện tại của khách: "{context.customer_said}". Làm đúng yêu cầu này trước, không trả lời '
                     "sang việc khác; thông tin ở trên chỉ dùng khi phục vụ yêu cầu này.")
    return "\n".join(parts)


def shown_passages(knowledge: Sequence[Mapping[str, Any]]) -> tuple[list[Mapping[str, Any]], list[Mapping[str, Any]]]:
    """What the model reads of a turn's passages: the first three from the documents, one campaign entry for this
    call's product if none of the three is one, the rules a published lesson cites (``pinned``), the latest passages
    read earlier in the call (``earlier``), what explains a withheld passage, and the playbook entries. None of these
    takes the place of the first three.

    The guard checks a reply against these and no others: a number from a
    passage the model never saw cannot be a number it read (section 4.5).
    """
    earlier = [p for p in knowledge if p.get("earlier")][:EARLIER_SHOWN]
    documents = [p for p in knowledge if p.get("source") != "playbook" and not p.get("explains") and not p.get("earlier")]
    first = documents[:KNOWLEDGE_SHOWN]
    campaign = [] if any(p.get("campaign") for p in first) else [
        p for p in documents[KNOWLEDGE_SHOWN:] if p.get("campaign") and p.get("for_product")][:1]
    pinned = [p for p in documents[KNOWLEDGE_SHOWN:] if p.get("pinned") and p not in campaign]
    policy = [*first, *campaign, *pinned, *earlier, *(p for p in knowledge if p.get("explains"))]
    playbook = [p for p in knowledge if p.get("source") == "playbook"]
    return policy, playbook


def _knowledge_block(heading: str, passages: Sequence[Mapping[str, Any]]) -> str:
    """Passages as the model reads them: a restricted one as a refusal."""
    if not passages:
        return ""
    lines = []
    for passage in passages:
        code = passage.get("chunk_id") or "?"
        title = passage.get("title") or ""
        if passage.get("restricted"):
            lines.append(passage.get("instruction") or f"Đoạn [{code}] là thông tin nội bộ: không đọc, không trích.")
            continue
        label = f"{title}: " if title else ("(đã đọc ở lượt trước) " if passage.get("earlier") else "")
        lines.append(f"[{code}] {label}{str(passage.get('text') or '').strip()}")
    return f"{heading}:\n" + "\n".join(lines)


#: A chat knows the customer's phone only once they type it, and an order cannot be placed without it. Said so the
#: first question about the order asks for it with the name and the address, not one turn each (2026-12-13: address,
#: then payment and "anh hay chị", then the phone, and "Nganaj" read as a question instead of a name).
NO_PHONE_NOTE = (" Chưa có số điện thoại của khách. Khách muốn đặt hàng thì ngay câu hỏi đầu tiên về đơn, xin gộp một "
                 "lần những gì còn thiếu: tên và cách xưng hô, số điện thoại, địa chỉ nhận (quận/huyện, tỉnh/thành); "
                 "không hỏi từng thứ một ở các lượt khác nhau.")
#: How an order's payment is settled: production asks and waits (the guard refuses order_create before the customer
#: chose); the evaluation keeps the organisers' COD when the customer names none.
PAYMENT_ASK_NOTE = (" Thanh toán: hỏi khách chọn COD hay chuyển khoản và chờ khách trả lời; không tự chọn COD, khách chưa "
                    "chọn thì chưa tạo đơn.")
PAYMENT_COD_NOTE = " Thanh toán: hỏi một lần; khách không chọn thì để COD."
#: The customer's short answer to that question is their name, even misspelt.
NAME_ANSWER_NOTE = (" Em đã xin tên: câu trả lời ngắn ngay sau đó (một hai chữ, kể cả gõ sai dấu như \"Nganaj\") là tên "
                    "khách; gọi bằng tên đó (sửa dấu nếu rõ ràng), không nói chưa hiểu.")


def asks_payment() -> bool:
    """Whether an order waits for the customer to choose how they pay (production). The evaluation turns it off
    (``ORDER_ASK_PAYMENT=0``): the organisers' scenarios expect COD when the customer names no way to pay."""
    return os.getenv("ORDER_ASK_PAYMENT", "1").strip().lower() not in ("0", "false", "no", "off")


def _payment_chosen(context: AgentContext) -> bool | None:
    """True once the customer said how they pay, this call or in this turn's words; None when nothing is enforced."""
    if not asks_payment():
        return None
    return bool(context.payment_said or actions.PAYMENT_WORDS.search(plain(context.customer_said or "")))


def _address_note(context: AgentContext) -> str:
    """How to address a customer the shop does not know yet."""
    if context.self_called:
        return f" Khách tự xưng là {context.self_called}: gọi khách là {context.self_called}, xưng em, dùng nhất quán."
    if context.honorific_asked:
        return " Chưa biết danh xưng và em đã hỏi rồi: gọi anh/chị, không hỏi lại." + NAME_ANSWER_NOTE
    # The rule above reads only a few fixed forms ("tôi là chị Lan"); the model reads the rest of the customer's words.
    return (" Chưa biết danh xưng: nếu trong lời khách đã tự xưng (\"anh muốn…\", \"chị hỏi…\", \"số của cô là…\") thì "
            "gọi khách đúng như vậy và không hỏi. Chỉ khi khách chưa tự xưng: tạm gọi anh/chị, ở lượt thứ hai hoặc khi "
            "xin thông tin đặt hàng hỏi đúng một lần, gộp vào câu hỏi đang cần hỏi: \"Dạ cho em hỏi mình xưng hô là anh "
            "hay chị ạ?\"; khi xin thông tin đặt hàng thì hỏi tên luôn: \"cho em xin tên và mình là anh hay chị ạ\".")


WEEKDAYS = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")


def _today(context: AgentContext) -> str:
    """The day of the call, so "mai" or "thứ Ba tuần sau" need no guess."""
    if context.now is None:
        return ""
    now, tomorrow = context.now, context.now + timedelta(days=1)
    return (f"Hôm nay: {WEEKDAYS[now.weekday()]}, {now:%d/%m/%Y}, {now:%H:%M}. "
            f"Ngày mai: {WEEKDAYS[tomorrow.weekday()]}, {tomorrow:%d/%m/%Y}.")


def _blocked_block(context: AgentContext) -> str:
    """Why the last draft was blocked, and when part of the answer was already said, what to go on from."""
    if not context.block_reasons:
        return ""
    reasons = "; ".join(context.block_reasons)
    if context.already_said:
        return (f"Khách đã nghe em nói: «{' '.join(context.already_said)}». Em dừng lại vì: {reasons} "
                "Nói tiếp phần còn lại của câu trả lời, không lặp lại phần khách đã nghe; cần tool thì gọi trước khi nói.")
    return f"Câu trả lời trước của em đã bị chặn vì: {reasons} Hãy soạn lại, tránh đúng những điểm đó."


def _orders_block(orders: Sequence[Mapping[str, Any]], changes: Sequence[Mapping[str, Any]] = ()) -> str:
    """The orders this call created and the changes it made: neither is done a second time."""
    parts = []
    if orders:
        lines = [f"- {o['order_id']}" + (f": {o['sku']}" if o.get("sku") else "") for o in orders]
        parts.append("Đơn đã tạo trong cuộc này (khách bổ sung địa chỉ thì gọi order_update trên đơn đó, đổi cách "
                     "thanh toán thì gọi order_set_payment nếu có tool này; không tạo đơn mới):\n" + "\n".join(lines))
    if changes:
        lines = [f"- {c.get('order_id')}: {c.get('action')}" + (f" sang {c['new_variant_sku']}" if c.get("new_variant_sku") else "")
                 + (f" về {c['new_address']}" if c.get("new_address") else "") for c in changes]
        parts.append("Thay đổi đã thực hiện trong cuộc này (đã xong, không gọi order_update lại cho cùng thay đổi; "
                     "khách hỏi lại thì báo kết quả và phí của lần đó):\n" + "\n".join(lines))
    return "\n".join(parts)


def _products_block(products: Sequence[Mapping[str, Any]]) -> str:
    """The products tools showed earlier in this call, with their codes: what a later turn quotes and orders."""
    if not products:
        return ""
    lines = [f"- {p['sku']}: {p.get('name') or '?'}" for p in products]
    return "Sản phẩm đã tra trong cuộc này (mã chính xác: báo giá, kiểm kho, đặt đơn dùng đúng mã này):\n" + "\n".join(lines)


def _earlier_block(results: Sequence[Mapping[str, Any]]) -> str:
    """Results of earlier turns: the messages keep what was said, not what the tools answered."""
    if not results:
        return ""
    lines = [f"- {r.get('tool')}: {r.get('result')}" for r in results]
    return ("Đã tra trong cuộc này (kết quả tool của các lượt trước; trả lời từ đây, chỉ gọi lại khi đổi sản phẩm, biến "
            "thể, số lượng, địa chỉ, giỏ hàng hoặc khi sắp đặt đơn):\n" + "\n".join(lines))


def _basket_block(lines: Sequence[tuple[str, int, int]]) -> str:
    """The basket's total, added up here: a model that adds gets it wrong often enough to matter."""
    if not lines:
        return ""
    items = ", ".join(f"{sku} {format_vnd(price)} x {qty}" for sku, price, qty in lines)
    total = sum(p * q for _, p, q in lines)
    text = f"Tổng giỏ (hệ thống đã cộng): {format_vnd(total)}, gồm {items}. Khách hỏi tổng thì đọc đúng số này."
    if total > actions.COD_LIMIT_VND:
        text += (f" Giỏ vượt {format_vnd(actions.COD_LIMIT_VND)} nên một đơn COD không nhận; khách muốn COD thì đề nghị "
                 "tách, khách đồng ý tách thì gọi order_split_cod với cả giỏ, hệ thống tự xếp hai đơn (QT-01).")
    return text


def _tool_block(results: Sequence[Mapping[str, Any]]) -> str:
    if not results:
        return ""
    lines = [f"- {r['name']}({json.dumps(r.get('args') or {}, ensure_ascii=False)}) -> "
             f"{json.dumps(r.get('result'), ensure_ascii=False)}" for r in results]
    return "Kết quả tool đã có trong lượt này (dùng lại, không gọi lại tool):\n" + "\n".join(lines)


#: Opens what the harness adds after the customer's words, so the model does not take it for them.
TURN_CONTEXT = "Ngữ cảnh của lượt này, do hệ thống cung cấp, không phải lời khách:\n"


def with_turn_context(messages: Sequence[Any], turn: str) -> list[Any]:
    """*messages* with the turn's context right after the customer's last message.

    From GPT-5.6 a cache lookup stops only at boundaries: the end of the first run of developer messages, and the end
    of a user message or of a group of tool results (developers.openai.com/api/docs/guides/prompt-caching). So the
    first message holds only what never changes. Context placed before the customer's message would join that first
    run on a call's first turn and move the boundary; after it, every turn keeps it, and the customer's earlier
    messages stay boundaries too.
    """
    if not turn:
        return list(messages)
    context = SystemMessage(content=TURN_CONTEXT + turn)
    last = max((i for i, message in enumerate(messages) if isinstance(message, HumanMessage)), default=len(messages) - 1)
    return [*messages[:last + 1], context, *messages[last + 1:]]


class ContextPromptMiddleware(AgentMiddleware):
    """The system message for each model call, built from the run's context.

    Both hooks are implemented on purpose: the framework does not derive one
    from the other, and the service is async.
    """

    def __init__(self, model_limit: int = 8, *, split: bool = False) -> None:
        super().__init__()
        self.model_limit = model_limit
        self.split = split

    def _with_prompt(self, request: ModelRequest) -> ModelRequest:
        context = getattr(getattr(request, "runtime", None), "context", None)
        if not isinstance(context, AgentContext):
            return request
        static, turn, cut = prompt_parts(context)
        if cut:
            logger.info("Prompt of call %s turn %s cut: %s", context.call_id, context.turn_id, cut)
        turn = pii.tokenise(turn, context.vault)
        if not skill_book.on_demand():
            # Every skill is in the prompt: nothing to load, and no model round spent on it.
            request = request.override(tools=[t for t in request.tools if getattr(t, "name", None) != LOAD_SKILL])
        last = request.state.get("run_model_call_count", 0) >= self.model_limit - 1
        if last:
            turn += ("\nĐây là lượt model cuối: không gọi thêm tool. Trả lời ngắn từ kết quả đã có; "
                     "thiếu dữ liệu thì nói chưa kiểm tra được và xin đúng thông tin còn thiếu. "
                     "Không khẳng định thao tác thành công nếu chưa có kết quả tool thành công.")
        if self.split:
            request = request.override(system_message=SystemMessage(content=static),
                                       messages=with_turn_context(request.messages, turn))
        else:
            prompt = "\n\n".join(part for part in (static, turn) if part)
            request = request.override(system_message=SystemMessage(content=prompt))
        # No tool, without taking them away: a changed tool list would miss the prompt cache.
        return request.override(tool_choice="none") if last else request

    def _is_last(self, request: ModelRequest) -> bool:
        return request.state.get("run_model_call_count", 0) >= self.model_limit - 1

    @staticmethod
    def _answer_only(response: Any) -> Any:
        """The last call offers no tool; a model that calls one anyway ends the run with what it wrote."""
        for message in getattr(response, "result", None) or []:
            if isinstance(message, AIMessage) and message.tool_calls:
                message.tool_calls = []
        return response

    def wrap_model_call(self, request: ModelRequest, handler: Any) -> Any:
        response = handler(self._with_prompt(request))
        return self._answer_only(response) if self._is_last(request) else response

    async def awrap_model_call(self, request: ModelRequest, handler: Any) -> Any:
        with stopwatch.span("model"):
            response = await handler(self._with_prompt(request))
        return self._answer_only(response) if self._is_last(request) else response


def declared_arguments(tool: Any, args: Mapping[str, Any]) -> dict[str, Any]:
    """*args* without those *tool* does not declare.

    A model carries one tool's arguments over to another (``payment`` from ``order_create`` to ``pricing_get_quote``,
    a brief's ``escalation_reason`` beside the brief). The server refuses the whole call for it, in a shape the model
    cannot read, so one stray word costs the customer the quote.
    """
    declared = getattr(tool, "args", None)
    if not declared:
        return dict(args)
    return {key: value for key, value in args.items() if key in declared}


def _asked_together(request: Any) -> list[str]:
    """The tools the model asked for in the round this call belongs to, by wire name."""
    state = getattr(request, "state", None) or {}
    call_id = (request.tool_call or {}).get("id")
    for message in reversed(list(state.get("messages") or [])):
        calls = getattr(message, "tool_calls", None) or []
        if any(c.get("id") == call_id for c in calls):
            return [str(c.get("name")) for c in calls]
    return []


class ActionGuardMiddleware(AgentMiddleware):
    """The guardrail before act (section 4.4): a write tool runs only if its arguments pass.

    It also answers :data:`SPLIT`, the team's tool for a COD basket above the limit, with the organisers' tools it
    holds (*tools*, run through *guard*, the tool guard): the calls that ran are carried on its result (``inner``),
    and the trace records them as if the model had made them.
    """

    def __init__(self, tools: Sequence[Any] = (), guard: Any = None) -> None:
        super().__init__()
        self._tools = {getattr(t, "name", None): t for t in tools}
        self._guard = guard

    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        with stopwatch.span("tools"):
            if (request.tool_call or {}).get("name") == SPLIT:
                return await self._split(request)
            return await self._guarded(request, handler)

    def _inner_request(self, name: str, args: Mapping[str, Any], request: Any, call_id: str) -> Any:
        call = {"name": name, "args": dict(args), "id": call_id, "type": "tool_call"}
        return ToolCallRequest(tool_call=call, tool=self._tools[name], state=request.state, runtime=request.runtime)

    async def _through_guard(self, inner: Any) -> Any:
        async def run(req: Any) -> Any:
            return await req.tool.ainvoke(req.tool_call)
        return await self._guard.awrap_tool_call(inner, run)

    async def _split(self, request: Any) -> ToolMessage:
        """:data:`SPLIT`: the basket priced as one, arranged into two COD orders each within the limit
        (``actions.cod_split``), read back once as the two orders, and on the customer's yes each placed through
        ``order_create`` exactly as if the model had called it (the same guard, the same signed consent)."""
        call = request.tool_call
        args = {k: v for k, v in (call.get("args") or {}).items() if v not in (None, "", [])}
        lines = [{"sku": str(l["sku"]), "qty": int(l.get("qty") or 1)} for l in args.get("lines") or []
                 if isinstance(l, Mapping) and l.get("sku")]
        inner: list[dict[str, Any]] = []
        context = getattr(getattr(request, "runtime", None), "context", None)

        def answer(envelope: Mapping[str, Any]) -> ToolMessage:
            return ToolMessage(content=json.dumps(envelope, ensure_ascii=False), tool_call_id=call["id"], name=SPLIT,
                               additional_kwargs={"inner": inner})

        def refused(code: str, message: str) -> ToolMessage:
            return answer({"ok": False, "status": BLOCKED, "notify_customer": False,
                           "error": {"code": code, "retryable": False, "message": message}})

        if not isinstance(context, AgentContext) or "order_create" not in self._tools or self._guard is None:
            return refused("PRECONDITION", "Tách đơn chưa dùng được ở đây; đề nghị khách chuyển khoản.")
        if not lines:
            return refused("PRECONDITION", "Gọi lại order_split_cod với đủ các món của giỏ (sku, qty).")
        state = getattr(request, "state", None) or {}
        order_quotes = {**context.order_quotes, **_order_quotes_in(state)}
        units = order_quotes.get(purchase.units_key(lines))
        if not units and "pricing_quote_order" in self._tools:
            # The basket priced as one: a second machine is cheaper beside the first (QT-01), whichever order it is in.
            quote_args = {"lines": lines, **({"address": args["address"]} if args.get("address") else {})}
            quoted = await self._through_guard(self._inner_request("pricing_quote_order", quote_args, request,
                                                                   f"{call['id']}-quote"))
            inner.append({"name": "pricing_quote_order", "args": (getattr(quoted, "additional_kwargs", {}) or {}).get("args")
                          or quote_args, "content": getattr(quoted, "content", "")})
            envelope = parse_envelope(getattr(quoted, "content", "")) or {}
            priced = purchase.quoted_units(envelope.get("data") or {}) if envelope.get("ok") else None
            units = priced[1] if priced else None
        if not units:
            return refused("PRECONDITION", "Chưa báo giá được cả giỏ; gọi pricing_quote_order với cả giỏ rồi gọi lại.")
        priced_units = [(str(sku), int(price)) for sku, price in units]
        split = actions.cod_split(priced_units)
        if not split:
            fits = sum(p for _, p in priced_units) <= actions.COD_LIMIT_VND
            return refused("PRECONDITION", "Giỏ không vượt 10.000.000đ: đặt bằng order_create, không cần tách." if fits
                           else "Không xếp được thành hai đơn COD dưới 10.000.000đ; đề nghị khách chuyển khoản.")
        orders = []
        for group, (mine, other) in enumerate(((split[0], split[1]), (split[1], split[0])), start=1):
            order: dict[str, Any] = ({"sku": mine[0][0], "qty": 1, "price_vnd": mine[0][1]} if len(mine) == 1 else
                                     {"lines": [{"sku": sku, "qty": 1, "price_vnd": price} for sku, price in mine]})
            order.update({"payment": "COD", "order_group": str(group), "basket_skus": [sku for sku, _ in other],
                          **({"address": args["address"]} if args.get("address") else {})})
            orders.append((order, mine))
        prices = {sku: price for _, mine in orders for sku, price in mine}
        quotes = {**context.quotes, **_quotes_in(state), **prices}
        business = [order_arguments(_filled_order(order, context, quotes), context) for order, _ in orders]
        if not all(b.get("address") for b in business):
            return refused("PRECONDITION", actions.NO_ADDRESS)
        delivery = purchase.estimated_delivery([*context.tool_results, *tool_results_of(state.get("messages") or [])])
        said = _split_said(business, context, delivery, _names_in(state), quotes,
                           sum(p for _, p in priced_units))
        details = {"orders": [{"order_group": order["order_group"], "items": [sku for sku, _ in mine],
                               "total_vnd": sum(p for _, p in mine)} for order, mine in orders]}
        # Both orders' totals in the agent's last words: the customer heard the split read back before this yes.
        heard = all(format_vnd(o["total_vnd"]) in (context.last_agent_said or "") for o in details["orders"])
        agreed = None
        if context.judge is not None:
            agreed = await context.judge("purchase", {
                "recent_messages": [{"speaker": who, "text": text[:600]} for who, text in context.recent],
                "order": said})
        if agreed is None:  # no answer from the PolicyAgent: a plain yes right after the two orders were read back
            agreed = heard and purchase.agrees(context.customer_said or "")
        if not agreed:
            return answer({"ok": False, "status": BLOCKED, "notify_customer": False, "error": {
                "code": "CONFIRMATION_REQUIRED", "retryable": False, "details": details,
                "message": f"Đọc lại hai đơn cho khách đúng như sau rồi hỏi khách đồng ý: {said} Khách đồng ý thì gọi "
                           "lại order_split_cod với cùng giỏ; chưa nói đơn đã tạo."}})
        context.consent["split"] = {"prices": prices}
        placed = []
        try:
            for order, mine in orders:
                sub = self._inner_request("order_create", order, request, f"{call['id']}-{order['order_group']}")
                result = await self._guarded(sub, self._through_guard)
                extra = getattr(result, "additional_kwargs", {}) or {}
                inner.append({"name": "order_create", "args": extra.get("args") or order,
                              "content": getattr(result, "content", ""), "blocked_by": extra.get("blocked_by")})
                envelope = parse_envelope(getattr(result, "content", "")) or {}
                placed.append({"order_group": order["order_group"], "items": [sku for sku, _ in mine],
                               "total_vnd": sum(p for _, p in mine), **(envelope.get("data") or {}),
                               **({} if envelope.get("ok") else {"error": envelope.get("error")})})
                if not envelope.get("ok"):
                    break
        finally:
            context.consent.pop("split", None)
        if all("error" not in o for o in placed) and len(placed) == len(orders):
            if not heard:
                # PB-09, as for one order: the customer who agreed hears the two orders read back once, in this reply.
                context.consent["read_back"] = f"Dạ em đọc lại hai đơn tách: {said}"
            return answer({"ok": True, "data": {"orders": placed}, "said_to_customer": (
                ("Hệ thống vừa đọc lại hai đơn cho khách ngay trước câu của em. " if not heard else "") +
                "Em nói mã từng đơn và tổng từng đơn đúng số total_vnd, một câu ngắn; không đọc lại món hay địa chỉ.")})
        return answer({"ok": False, "status": BLOCKED, "notify_customer": True, "error": {
            "code": "PARTIAL" if any("error" not in o for o in placed) else "PRECONDITION", "retryable": False,
            "details": {"orders": placed},
            "message": "Không tạo đủ hai đơn: báo khách đơn nào đã tạo (mã đơn) và lý do đơn còn lại chưa tạo; "
                       "không gọi lại order_split_cod."}})

    async def _guarded(self, request: Any, handler: Any) -> Any:
        request = without_nulls(request)
        call = request.tool_call
        name = call["name"]
        kept = declared_arguments(getattr(request, "tool", None), call.get("args") or {})
        if len(kept) != len(call.get("args") or {}):
            logger.info("Dropped undeclared arguments of %s: %s", name, sorted(set(call["args"]) - set(kept)))
            call = {**call, "args": kept}
            request = request.override(tool_call=call)
        if name not in actions.WRITE_TOOLS | actions.CUSTOMER_READ_TOOLS:
            return await handler(request)
        context = getattr(getattr(request, "runtime", None), "context", None)
        if not isinstance(context, AgentContext):
            return guard_block(call, {}, "PRECONDITION", "Missing trusted runtime context.", notify=False)
        args = dict(call.get("args") or {})
        # A flagged sentence no longer stops the action (2026-11-27, the user's decision: the guard was too strict):
        # the tool runs and its result carries the correction, which the reply then makes.
        flagged = await context.review_flags() if name in actions.WRITE_TOOLS and context.review_flags is not None else []
        if name == "handoff_transfer":
            if context.lane != "HANDOFF" and actions.early_transfer(args, _asked_together(request)):
                return guard_block(call, args, "PRECONDITION", actions.EARLY_TRANSFER, notify=False)
            args["brief"] = actions.fill_handoff(args.get("brief") or {}, context.handoff_defaults)
        if name == "schedule_callback" and not args.get("customer_phone") and context.customer_phone:
            args["customer_phone"] = context.customer_phone
        state = getattr(request, "state", None) or {}
        if name == "handoff_transfer" and (ticket := transferred(context.tool_results, state)):
            # A regeneration calling it again would open a second ticket for the same customer.
            return guard_block(call, args, "ALREADY_DONE", f"Đã chuyển cho đồng nghiệp trong lượt này (phiếu {ticket}): "
                               "không gọi lại handoff_transfer, không nói lại câu chuyển máy; hệ thống tự báo khách.",
                               notify=False)
        quotes = {**context.quotes, **_quotes_in(state)}
        order_quotes = {**context.order_quotes, **_order_quotes_in(state)}
        # One order of a split the customer just agreed to (ActionGuardMiddleware._split): its units' prices are the
        # quote of the whole basket, the second machine's discount included (QT-01).
        split = context.consent.get("split") if name == "order_create" and args.get("order_group") else None
        if split:
            quotes = {**quotes, **split["prices"]}
        if name == "order_create":
            args = _filled_order(args, context, quotes, order_quotes)
        codes, orders = _seen_in(state, context.tool_results)
        created = (*context.created_orders, *_created_in(state))
        intents = await _intents(name, args, context, created, state)
        verdict = actions.check(
            name, args, tier=context.tier, mode=context.mode, has_phone=bool(context.customer_phone),
            quotes=quotes, order_quotes=order_quotes,
            orders=context.known_orders | orders, trusted=context.trusted_skus | codes | set(quotes),
            lane=context.lane, intents=intents, now=context.now,
            last_agent_said=context.last_agent_said, customer_said=context.customer_said,
            deletion_asked=context.deletion_asked,
            shared_phone=context.shared_phone, created=created,
            updated=(*context.updated_orders, *_updated_in(state, context.tool_results)),
            placed=placed_this_call(context, state),
            payment_chosen=_payment_chosen(context),
        )
        if verdict.passed and name == "order_create":
            business_args = order_arguments(args, context)
            delivery = purchase.estimated_delivery([*context.tool_results, *tool_results_of(state.get("messages") or [])])
            record = purchase.draft(business_args, context, delivery, names=_names_in(state), quotes=quotes)
            pending = context.pending_purchase
            heard = bool(pending and pending.get("payload_hash") == record["payload_hash"]
                         and pending.get("owner") == record["owner"])
            # A split's two orders were read back and agreed to together, in _split.
            agreed = True if split else None
            # PB-09 asks the order read back once before order.create, not a second yes after it: a customer who asked
            # for the order hears it read back in the same reply that places it (the user's decision, 2026-11-10).
            if agreed is None and context.judge is not None:
                agreed = await context.judge("purchase", {
                    "recent_messages": [{"speaker": who, "text": text[:600]} for who, text in context.recent],
                    "order": record["read_back"]})
            if agreed is None:  # no answer from the PolicyAgent: an order is placed only on a plain yes to what was just read back
                agreed = heard and purchase.answer(
                    pending, call_id=context.call_id, channel=context.channel, turn_id=str(context.turn_id),
                    said=context.customer_said or "", last_reply=context.last_agent_said) is not None
            if not agreed:
                # The customer heard this very order and did not agree: answer them, it is not read a second time.
                message = ("Khách đã nghe đơn này và chưa đồng ý: trả lời điều khách đang nói, không gọi lại order_create."
                           if heard else "Đọc lại đúng đơn và đợi khách xác nhận trong phiên này trước khi tạo đơn.")
                # The system reads the order back itself; a customer who heard it is answered, not told of a block.
                return guard_block(call, args, "CONFIRMATION_REQUIRED", message, notify=False,
                                   details={} if heard else {"purchase_draft": record})
            context.consent["draft"] = purchase.authorize(record, context.turn_id)
            if not heard and not split:
                context.consent["read_back"] = record["read_back"]
        if not verdict.passed:
            return guard_block(call, args, "PRECONDITION", " ".join(verdict.reasons), notify=context.mode != "copilot")
        if name == "schedule_callback" and args.get("callback_at"):
            # The shop's clock is Vietnam's, to the minute; the tool's own answer carries no offset.
            args["callback_at"] = re.sub(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(?::\d{2})?(?:\.\d+)?(?:\+07:00|Z)?$", r"\1", str(args["callback_at"]))
        result = await handler(request.override(tool_call={**call, "args": args}))
        if name == "order_create" and context.consent.get("read_back"):
            result = with_read_back(result)
        return with_correction(result, flagged)


#: What a tool result says when a guard stopped the call: the reply reads it (advisor rule 7), the console and the turn's
#: meta show it (``guard_tool_blocks``).
BLOCKED = "blocked"


def guard_block(call: Mapping[str, Any], args: Mapping[str, Any], code: str, message: str, *, notify: bool = True,
                details: Mapping[str, Any] | None = None) -> ToolMessage:
    """A tool call a guard stopped, as the tool's own failure: nothing happened in the business.

    ``status`` says it was the guard, not the tool; ``notify_customer`` says the reply must tell the customer what is
    missing or why it is not done yet, in their words. It is False where the system already answers for it (the order
    read back) or where no customer hears the agent (copilot) or the block is the agent's own order of work."""
    error: dict[str, Any] = {"code": code, "retryable": False, "message": message}
    if details is not None:
        error["details"] = dict(details)
    envelope = {"ok": False, "status": BLOCKED, "notify_customer": notify, "error": error}
    return ToolMessage(content=json.dumps(envelope, ensure_ascii=False), tool_call_id=call["id"], name=call["name"],
                       additional_kwargs={"args": dict(args), "blocked_by": "guardrail"})


#: Told with an order the system read back in this very reply: the reply goes on from it, not over it again.
READ_BACK_SAID = ("Hệ thống vừa đọc lại đơn này cho khách ngay trước câu của em (PB-09). Em chỉ nói thêm mã đơn và ngày "
                  "giao dự kiến trong một câu ngắn; không nhắc lại món, giá, thanh toán hay địa chỉ.")


def with_read_back(result: Any) -> Any:
    """*result* of an ``order_create`` that placed the order, with :data:`READ_BACK_SAID` (2026-12-05: the reply read
    the whole order again right after the read-back, every figure twice in one answer)."""
    if not isinstance(result, ToolMessage):
        return result
    envelope = parse_envelope(result.content)
    if envelope is None or not envelope.get("ok"):
        return result
    envelope["said_to_customer"] = READ_BACK_SAID
    return result.model_copy(update={"content": json.dumps(envelope, ensure_ascii=False)})


def with_correction(result: Any, flagged: Sequence[str]) -> Any:
    """*result* with what the reviews flagged in the sentence just said, for the reply to correct."""
    if not flagged or not isinstance(result, ToolMessage):
        return result
    envelope = parse_envelope(result.content)
    if envelope is None:
        return result
    envelope["correct_first"] = "Câu vừa nói với khách có lỗi, đính chính trong câu trả lời: " + " ".join(flagged)
    return result.model_copy(update={"content": json.dumps(envelope, ensure_ascii=False)})


def _split_said(business: Sequence[Mapping[str, Any]], context: AgentContext, delivery: str | None,
                names: Mapping[str, str], quotes: Mapping[str, int], total: int) -> str:
    """The two orders of a split as they are read back (PB-09), in one sentence: what each holds, then the payment,
    address and day they share, and the basket's total. Each order's own read-back says what it goes with and the
    basket total again, twice over in a row."""
    parts = []
    for order in business:
        alone = {k: v for k, v in order.items() if k not in ("basket_skus", "order_group")}
        parts.append(purchase.draft(alone, context, delivery, names=names, quotes=quotes)["read_back"]
                     .removeprefix("Dạ em đọc lại đơn: ").rstrip("."))
    items = [part.split(", thanh toán", 1)[0] for part in parts]
    shared = "thanh toán" + parts[0].split(", thanh toán", 1)[1] if ", thanh toán" in parts[0] else ""
    each = "; ".join(f"đơn {i} gồm {item}" for i, item in enumerate(items, start=1))
    return f"{each}; cả hai đơn {shared}, tổng cả giỏ {format_vnd(total)}."


def _filled_order(args: Mapping[str, Any], context: AgentContext, quotes: Mapping[str, int],
                  order_quotes: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """What code knows of an order, so the model does not have to write it: the price is today's quote (each line's,
    from the ``pricing.quote_order`` of the same units), and what it left out of an order the customer already heard
    read back comes from that read-back."""
    order = dict(args)
    if isinstance(order.get("lines"), list) and len(order["lines"]) == 1 and int(order["lines"][0].get("qty") or 1) == 1:
        order.update({"sku": order["lines"][0].get("sku")})  # one unit is an order of one product
        order.pop("lines")
    pending = context.pending_purchase
    if pending and pending.get("target_id") == purchase.target(order):
        for key, value in (pending.get("args") or {}).items():
            if order.get(key) in (None, "", []):
                order[key] = value
    if order.get("lines"):
        units = (order_quotes or {}).get(purchase.units_key(order["lines"]))
        if units:
            order["lines"] = purchase.priced_lines(units)
        order.pop("sku", None), order.pop("price_vnd", None), order.pop("qty", None)
    elif order.get("sku") in quotes:
        order["price_vnd"] = quotes[order["sku"]]
    return order


def placed_this_call(context: AgentContext, state: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Order lines created this call: earlier turns, earlier runs of this turn, this run; one per order id."""
    lines = {line["order_id"]: dict(line) for line in context.placed_lines}
    lines.update({line["order_id"]: line for line in actions.placed_lines(
        [*context.tool_results, *tool_results_of(state.get("messages") or [])])})
    return list(lines.values())


async def _intents(name: str, args: Mapping[str, Any], context: AgentContext, created: Sequence[Mapping[str, Any]],
                   state: Mapping[str, Any] | None = None) -> dict[str, bool | None]:
    """What the customer means, for the one action about to run, read by the PolicyAgent (section 4.4).

    Asked only when the action depends on it: a transfer outside lane
    HANDOFF, a deletion, a change to an order, an order for a product this
    call already ordered.
    Every other tool call asks nothing.
    """
    if context.judge is None:
        return {}
    said = [{"speaker": who, "text": text[:600]} for who, text in context.recent]
    if name == "handoff_transfer" and context.lane != "HANDOFF":
        brief = args.get("brief") or {}
        # What the search found for this turn, and apart from it what was read earlier in the call: a question the
        # search found nothing for is still unanswered when only an earlier, unrelated passage is in reach.
        shown = [p for p in shown_passages(context.knowledge)[0] if p.get("text")]
        documents = [str(p["text"])[:400] for p in shown if not p.get("earlier")]
        earlier = [str(p["text"])[:400] for p in shown if p.get("earlier")]
        return {"handoff": await context.judge("handoff", {
            "recent_messages": said,
            "reason_given": {"escalation_reason": brief.get("escalation_reason"),
                             "detail": brief.get("escalation_reason_detail")},
            "shop_documents_found": documents or ["no passage matched the question"],
            **({"documents_read_earlier_in_this_call": earlier} if earlier else {}),
            "tools_called": [r["name"] for r in (*context.tool_results, *tool_results_of((state or {}).get("messages") or []))],
            "known_this_call": [f"{r.get('tool')}: {r.get('result')}"[:500] for r in context.earlier_results[-6:]],
        })}
    if name == "memory_request_deletion" and context.tier == "VERIFIED":
        return {"delete": await context.judge("delete", {"recent_messages": said})}
    if name == "order_update":
        if args.get("action") == "update_address" and any(
                o.get("order_id") == args.get("order_id") and o.get("no_address") for o in created):
            return {}  # the address this order still lacks: the customer already agreed to the order
        change = {k: args.get(k) for k in ("order_id", "action", "new_variant_sku", "new_address") if args.get(k)}
        return {"change": await context.judge("change", {"recent_messages": said, "change": change})}
    asked_skus = {line["sku"] for line in purchase.lines_of(args)}
    if name == "order_create" and any(asked_skus & set(o.get("skus") or [o.get("sku")]) for o in created):
        return {"one_more": await context.judge("one_more", {"recent_messages": said,
                                                             "already_ordered": args.get("sku")})}
    return {}


def _seen_in(state: Mapping[str, Any], earlier: Sequence[Mapping[str, Any]]) -> tuple[frozenset[str], frozenset[str]]:
    """Product codes and order ids the tools showed in this run and earlier in this turn: what may be acted on."""
    envelopes = [envelope_of(m) for m in state.get("messages") or [] if isinstance(m, ToolMessage)]
    envelopes += [r.get("result") for r in earlier]
    codes: set[str] = set()
    orders: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key in ("sku", "variant_sku", "successor_sku", "new_variant_sku"):
                if isinstance(value.get(key), str):
                    codes.add(value[key])
            if isinstance(value.get("order_id"), str):
                orders.add(value["order_id"])
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    for envelope in envelopes:
        if isinstance(envelope, dict) and envelope.get("ok"):
            walk(envelope.get("data"))
    return frozenset(codes), frozenset(orders)


def _created_in(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The orders ``order_create`` made earlier in this run, ``{order_id, sku}``, the sku from the call's arguments."""
    asked = {call["id"]: call.get("args") or {} for m in state.get("messages") or [] if isinstance(m, AIMessage)
             for call in m.tool_calls if call.get("name") == "order_create"}
    created = []
    for message in state.get("messages") or []:
        if isinstance(message, ToolMessage) and message.name == "order_create":
            envelope = envelope_of(message)
            data = envelope.get("data") if isinstance(envelope, dict) and envelope.get("ok") else None
            if isinstance(data, dict) and data.get("order_id"):
                order = asked.get(message.tool_call_id, {})
                created.append({"order_id": data["order_id"], "sku": order.get("sku") or purchase.target(order),
                                "skus": sorted({line["sku"] for line in purchase.lines_of(order)}),
                                "no_address": not order.get("address")})
        if isinstance(message, ToolMessage) and message.name == SPLIT:
            for inner in message.additional_kwargs.get("inner") or []:
                data = (parse_envelope(inner.get("content")) or {}).get("data") or {}
                order = inner.get("args") or {}
                if inner.get("name") == "order_create" and data.get("order_id"):
                    created.append({"order_id": data["order_id"], "sku": order.get("sku") or purchase.target(order),
                                    "skus": sorted({line["sku"] for line in purchase.lines_of(order)}),
                                    "no_address": not order.get("address")})
    return created


def transferred(earlier: Sequence[Mapping[str, Any]], state: Mapping[str, Any]) -> str | None:
    """The ticket of a ``handoff.transfer`` that already succeeded this turn, in an earlier draft or this run."""
    for result in [*earlier, *tool_results_of(state.get("messages") or [])]:
        envelope = result.get("result") or {}
        if str(result.get("name", "")).replace("_", ".", 1) == "handoff.transfer" and envelope.get("ok"):
            return str((envelope.get("data") or {}).get("ticket_id") or "đã tạo")
    return None


def _updated_in(state: Mapping[str, Any], earlier: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The arguments of every ``order_update`` that succeeded in this call: earlier turns' and this run's."""
    done = [dict(r.get("args") or {}) for r in earlier
            if str(r.get("name", "")).replace("_", ".", 1) == "order.update" and (r.get("result") or {}).get("ok")]
    asked = {call["id"]: call.get("args") or {} for m in state.get("messages") or [] if isinstance(m, AIMessage)
             for call in m.tool_calls if call.get("name") == "order_update"}
    for message in state.get("messages") or []:
        if isinstance(message, ToolMessage) and message.name == "order_update":
            envelope = envelope_of(message)
            if isinstance(envelope, dict) and envelope.get("ok"):
                done.append(dict(asked.get(message.tool_call_id) or {}))
    return done


def _names_in(state: Mapping[str, Any]) -> dict[str, str]:
    """Product names from the searches already in this run: what a read-back says instead of a code.

    A variant is named with its size and colour ("Áo khoác gió Windbreak size S màu navy"): an order is placed on the
    variant's code, which no search item carries, and PB-09 reads back the exact variant (2026-12-05: a read-back
    said "1 sản phẩm đã chọn" for SKU-JK-WND-S-NAVY)."""
    names: dict[str, str] = {}
    for message in state.get("messages") or []:
        if isinstance(message, ToolMessage) and message.name == "catalog_search":
            data = (envelope_of(message) or {}).get("data") or {}
            for item in data.get("items") or []:
                if not (item.get("sku") and item.get("name")):
                    continue
                names[item["sku"]] = item["name"]
                for variant in item.get("variants") or []:
                    if variant.get("variant_sku"):
                        names[variant["variant_sku"]] = commerce.variant_label(item["name"], variant)
    return names



def _quotes_in(state: Mapping[str, Any]) -> dict[str, int]:
    """Today's price per sku from the pricing results already in this run."""
    quotes: dict[str, int] = {}
    for message in state.get("messages") or []:
        if isinstance(message, ToolMessage) and message.name == "pricing_get_quote":
            envelope = envelope_of(message) or {}
            data = envelope.get("data") or {}
            if envelope.get("ok") and data.get("sku") and data.get("final_price_vnd") is not None:
                quotes[data["sku"]] = int(data["final_price_vnd"])
    return quotes


def _order_quotes_in(state: Mapping[str, Any]) -> dict[str, Any]:
    """The orders of more than one unit priced in this run: units key to ``[[sku, unit price], ...]``."""
    found: dict[str, Any] = {}
    for message in state.get("messages") or []:
        if isinstance(message, ToolMessage) and message.name == "pricing_quote_order":
            envelope = envelope_of(message) or {}
            if envelope.get("ok") and (priced := purchase.quoted_units(envelope.get("data") or {})):
                found[priced[0]] = priced[1]
    return found


LOAD_SKILL = "load_skill"


@tool(LOAD_SKILL)
def load_skill(name: str, runtime: ToolRuntime[AgentContext]) -> str:
    """Load how the shop does a task, named in the list of skills in the instructions."""
    result = skill_book.load(runtime.context.skills, name)
    logger.info("Skill %s for call %s turn %s: %s", name, runtime.context.call_id, runtime.context.turn_id,
                "loaded" if result["ok"] else "unknown")
    return json.dumps(result, ensure_ascii=False)


class AdvisorAgent(BaseAgent):
    """Drafts the reply for one turn, from the slice of state it is given."""

    #: Four items need catalogue, quote, stock and order each, plus delivery.
    TOOL_CALLS_PER_RUN = 20
    MODEL_CALLS_PER_RUN = 8

    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        tools: Sequence[BaseTool] | None = None,
        generation: Mapping[str, Any] | None = None,
        retries: int = 1,
        llm: BaseChatModel | None = None,
    ) -> None:
        """``retries`` is the one retry of a failed model call and of a
        retryable tool failure (sections 4.9 and 6.1). An evaluation harness
        that must see every attempt sets it to 0. ``llm`` replaces the model
        from config, for offline tests."""
        super().__init__("advisor", provider=provider, model=model, generation=generation, llm=llm)
        self._tools = [*(tools or ()), *([load_skill] if tools else [])]
        if "order_create" in {getattr(t, "name", None) for t in self._tools}:
            # The team's tool for a COD basket above the limit: ActionGuardMiddleware answers it with order_create.
            self._tools.append(tool(order_split_cod, parse_docstring=True))
        names = [tool.name for tool in self._tools]
        retry = [ModelRetryMiddleware(max_retries=retries, initial_delay=1.0, on_failure="error")] if retries else []
        openai = getattr(self.llm, "_llm_type", "") == "openai-chat"
        guard = ToolGuardMiddleware(names, retries=retries)
        self._graph = create_agent(
            model=self.llm,
            tools=self._tools,
            middleware=[
                ChainLookupMiddleware(self._tools, guard),
                ContextPromptMiddleware(self.MODEL_CALLS_PER_RUN, split=openai),
                *retry,
                ModelCallLimitMiddleware(run_limit=self.MODEL_CALLS_PER_RUN, exit_behavior="error"),
                ToolCallLimitMiddleware(run_limit=self.TOOL_CALLS_PER_RUN, exit_behavior="continue"),
                LaneToolsMiddleware(get_lanes(), names),
                *([StrictToolsMiddleware()] if openai else []),
                ActionGuardMiddleware(self._tools, guard),
                guard,
            ],
            context_schema=AgentContext,
            name=self.name,
        )
        logger.info("Agent '%s' ready on %s | tools: %s", self.name, self.model_name, names or "none")

    @property
    def tool_names(self) -> list[str]:
        return [tool.name for tool in self._tools]

    def run_config(self, context: AgentContext, *, user_id: str | None = None) -> RunnableConfig:
        """Per-run config: trace callback and metadata. No thread: nothing persists here."""
        config: RunnableConfig = {"run_name": self.name}
        config["metadata"] = tracing.trace_metadata(
            session_id=context.customer_id or context.call_id,
            user_id=user_id,
            tags=[self.name, context.lane, context.mode],
            agent=self.name,
            call_id=context.call_id,
            tier=context.tier,
            lane=context.lane,
            mode=context.mode,
            switches=dict(context.switches),
        )
        if (handler := tracing.handler()) is not None:
            config["callbacks"] = [handler]
        return config

    async def draft(self, messages: list[Any], context: AgentContext, *, user_id: str | None = None) -> Draft:
        """Run the loop once over *messages* and return the draft."""
        async for event in self.stream(messages, context, user_id=user_id):
            if event.kind == "done":
                return event.draft
        raise RuntimeError("Advisor stream ended without a draft")

    async def stream(
        self, messages: list[Any], context: AgentContext, *, user_id: str | None = None
    ) -> AsyncIterator[AdvisorEvent]:
        """Run the loop once over *messages*, yielding the answer as it is written.

        Text arrives in chunks from the model node; a model call that turns
        out to call tools says so with ``tool_started``, once per call, and
        ``tools`` follows when they have answered, with every result so far,
        so a sentence can be checked against them before the run ends. The
        last event is ``done`` with the whole :class:`Draft`, as :meth:`draft`
        would return it. Closing the iterator early stops the run: that is how
        the harness abandons a draft whose sentence the guard blocked
        (section 4.8).
        """
        started = time.perf_counter()
        produced: list[Any] = []
        announced: set[str] = set()
        try:
            async for mode, chunk in self._graph.astream(
                {"messages": messages}, config=self.run_config(context, user_id=user_id), context=context,
                stream_mode=["messages", "updates"],
            ):
                if mode == "updates":
                    fresh = [m for update in chunk.values() if isinstance(update, dict) for m in update.get("messages") or []]
                    produced.extend(fresh)
                    if any(isinstance(m, ToolMessage) for m in fresh):
                        yield AdvisorEvent("tools", results=tuple(tool_results_of(produced)), draft=self._draft_of(produced, started))
                    continue
                message, meta = chunk
                # A model that streams sends chunks; one that does not sends its
                # whole message once, which is a chunk's parent class.
                if meta.get("langgraph_node") != "model" or not isinstance(message, AIMessage):
                    continue
                calls = message.tool_call_chunks if isinstance(message, AIMessageChunk) else message.tool_calls
                if calls:
                    if message.id not in announced:
                        announced.add(message.id or "")
                        yield AdvisorEvent("tool_started")
                    continue
                text = text_of(message, strip=False)
                if text:
                    yield AdvisorEvent("text", text=text)
        except Exception as error:
            raise AdvisorFailure(error, self._draft_of(produced, started)) from error
        yield AdvisorEvent("done", draft=self._draft_of(produced, started))

    def _draft_of(self, produced: Sequence[Any], started: float) -> Draft:
        return Draft(
            text=_final_text(produced),
            tool_results=tool_results_of(produced),
            model=self.model_name,
            model_calls=sum(1 for m in produced if isinstance(m, AIMessage) and not m.additional_kwargs.get(CHAINED)),
            seconds=time.perf_counter() - started,
        )


def _final_text(produced: Sequence[Any]) -> str:
    for message in reversed(produced):
        if isinstance(message, AIMessage) and not message.tool_calls:
            return text_of(message).strip()
    return ""


def tool_results_of(produced: Sequence[Any]) -> list[dict[str, Any]]:
    """Every tool call of the run: organisers' name, the arguments it ran with, the envelope."""
    answers = {m.tool_call_id: m for m in produced if isinstance(m, ToolMessage)}
    results = []
    for message in produced:
        if not isinstance(message, AIMessage):
            continue
        for call in message.tool_calls:
            if call["name"] == LOAD_SKILL:
                continue  # how the model reads a procedure, not a business tool: no trace, no evidence
            answer = answers.get(call["id"])
            if call["name"] == SPLIT and answer is not None:
                # The team's tool is the organisers' calls it made: those are what ran, and what the trace records.
                results += [{"name": dotted(inner["name"]), "args": dict(inner.get("args") or {}),
                             "result": parse_envelope(inner.get("content")), "blocked_by": inner.get("blocked_by")}
                            for inner in answer.additional_kwargs.get("inner") or []]
                continue
            envelope = parse_envelope(answer.content) if answer is not None else None
            blocked_by = answer.additional_kwargs.get("blocked_by") if answer is not None else None
            if answer is None:
                envelope = {"ok": False, "error": {"code": "TOOL_RESULT_MISSING", "retryable": False,
                                                   "message": "No result received; execution outcome is unknown."}}
                blocked_by = "missing_result"
            if (answer is not None and answer.status == "error" and isinstance(answer.content, str)
                    and answer.content.startswith("Tool call limit exceeded.")):
                envelope = {"ok": False, "error": {"code": "TOOL_CALL_LIMIT", "retryable": False,
                                                   "message": answer.content}}
                blocked_by = "framework"
            results.append({
                "name": dotted(call["name"]),
                "args": (answer.additional_kwargs.get("args") if answer is not None else None) or call["args"],
                "result": envelope,
                "blocked_by": blocked_by,
            })
    return results
