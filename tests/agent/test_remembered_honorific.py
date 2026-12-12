"""How a customer called themselves is kept for the next call, and the website's greeting is not said twice.

- intake.honorific reads "chị muốn hỏi…" as the customer calling themselves chị, never "có cần…" as cô;
- after_call turns the last such form into an ``honorific`` fact (the rules, no model);
- the next call's brief uses it when the profile has none (nodes ``remembered_honorific``);
- the first answer of a web chat is told the widget already greeted (``web_greeted``).
"""
from datetime import datetime, timezone

import pytest

from ai_agent_service.agents.advisor import WEB_GREETED_NOTE, AgentContext, lane_instruction
from ai_agent_service.components.intake.honorific import self_reference
from ai_agent_service.components.memory import gate
from ai_agent_service.pipeline.cold.after_call import honorific_said
from ai_agent_service.pipeline.hot.nodes import remembered_honorific

NOW = datetime(2026, 10, 15, 10, tzinfo=timezone.utc)


@pytest.mark.parametrize("said, form", [
    ("Chị muốn hỏi máy lọc nước", "chị"),
    ("Dạ anh cần đặt một cái", "anh"),
    ("Cô hỏi giá cái này với", "cô"),
    ("Ừ. Chú đang tìm nồi cơm điện", "chú"),
    ("tôi là chị Lan", "chị"),
    # Addressing the shop, or not a form of address at all.
    ("Chị ơi cho em hỏi", None),
    ("Chào chị, shop còn hàng không", None),
    ("Có cần đặt cọc không em", None),
    ("Chỉ muốn hỏi giá thôi", None),
    ("Anh có bán máy lọc không", None),
])
def test_how_the_customer_calls_themselves(said, form):
    assert self_reference(said) == form


def test_the_answer_to_the_agents_question_counts():
    assert self_reference("chị ạ", agent_asked="Dạ cho em hỏi mình xưng hô là anh hay chị ạ?") == "chị"


def test_after_call_keeps_the_last_form_as_a_fact():
    transcript = [
        {"speaker": "customer", "text": "Cho em hỏi máy lọc nước", "turn": 1},
        {"speaker": "agent", "text": "Dạ cho em hỏi mình xưng hô là anh hay chị ạ?", "turn": 1},
        {"speaker": "customer", "text": "chị nhé", "turn": 2},
    ]
    [fact] = honorific_said(transcript)
    assert (fact.slot, fact.value, fact.said_by, fact.turn) == ("honorific", "chị", "customer", 2)
    assert gate.check(fact, [], open_notes=0).passed


def test_a_call_with_no_form_keeps_nothing():
    assert honorific_said([{"speaker": "customer", "text": "Cho em hỏi giá", "turn": 1}]) == []


def test_the_next_call_reads_it():
    facts = [{"slot": "budget_vnd", "value": 5_000_000, "status": "active"},
             {"slot": "honorific", "value": "chị", "status": "active"}]
    assert remembered_honorific(facts) == "chị"
    assert remembered_honorific([{"slot": "honorific", "value": "anh", "status": "superseded"}]) is None


def context(**changes):
    return AgentContext(**{"call_id": "c", "lane": "CONTINUITY", "tier": "VERIFIED", "now": NOW, "channel": "web",
                           "phase": "turn", **changes})


def test_the_first_web_answer_does_not_greet_again():
    assert WEB_GREETED_NOTE in lane_instruction(context())


@pytest.mark.parametrize("changes", [
    {"last_agent_said": "Dạ em chào chị Oanh."},  # not the first answer
    {"channel": "hotline"},                         # a phone call greets on its own opening turn
    {"phase": "opening"},
    {"mode": "copilot"},
])
def test_otherwise_no_note(changes):
    assert WEB_GREETED_NOTE not in lane_instruction(context(**changes))


def test_the_organisers_trace_leaves_out_the_shops_own_slots():
    from ai_agent_service.pipeline.eval.trace import memory_writes

    written = memory_writes([{"key": "budget_vnd", "value": 5_000_000}, {"key": "honorific", "value": "chị"}])
    assert [w["key"] for w in written] == ["budget_vnd"]


def test_a_chat_without_a_phone_asks_for_it_with_the_name_and_address():
    from ai_agent_service.agents.advisor import NO_PHONE_NOTE, prompt_parts

    _, turn, _ = prompt_parts(context(tier="UNKNOWN", lane="NEW"))
    assert NO_PHONE_NOTE.strip() in turn
    _, turn, _ = prompt_parts(context(tier="UNKNOWN", lane="NEW", customer_phone="0901234567"))
    assert "Chưa có số điện thoại" not in turn


def test_asking_the_name_counts_as_asking_how_to_address():
    from ai_agent_service.agents.advisor import NAME_ANSWER_NOTE, prompt_parts
    from ai_agent_service.components.intake.honorific import ASKED
    from ai_agent_service.components.intake.text import plain

    assert ASKED.search(plain("Dạ cho em xin tên, số điện thoại và địa chỉ nhận hàng ạ"))
    _, turn, _ = prompt_parts(context(tier="UNKNOWN", lane="NEW", honorific_asked=True))
    assert NAME_ANSWER_NOTE.strip() in turn
