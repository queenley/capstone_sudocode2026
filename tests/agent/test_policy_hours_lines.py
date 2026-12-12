"""What the harness says and allows by the shop's hours (LN-01, LN-02) and the customer's form of address."""

from datetime import datetime
from types import SimpleNamespace

import pytest

from ai_agent_service.components import clock
from ai_agent_service.components.guardrails import actions, fallback
from ai_agent_service.pipeline.hot import nodes
from ai_agent_service.pipeline.hot.state import HotContext

THURSDAY_10 = datetime(2026, 10, 15, 10, tzinfo=clock.VIETNAM)
THURSDAY_22 = datetime(2026, 10, 15, 22, tzinfo=clock.VIETNAM)
SUNDAY_10 = datetime(2026, 10, 18, 10, tzinfo=clock.VIETNAM)
HOLIDAY_10 = datetime(2026, 10, 26, 10, tzinfo=clock.VIETNAM)


def test_the_handoff_line_addresses_the_customer_as_they_are_known():
    said = fallback.bridging("chị", THURSDAY_10)
    assert "chị" in said and "anh/chị" not in said and "ngay" in said
    assert fallback.is_bridging(said)


@pytest.mark.parametrize("now,opening", [(THURSDAY_22, "08:00 thứ Sáu 16/10/2026"),
                                         (HOLIDAY_10, "10:00 thứ Ba 27/10/2026")])
def test_out_of_hours_the_handoff_line_promises_no_one_now(now, opening):
    said = fallback.bridging("anh", now)
    assert "ngay" not in said and "ngoài giờ làm việc" in said and opening in said
    # Still the handoff line: respond does not add another after it.
    assert fallback.is_bridging(said)


@pytest.mark.asyncio
async def test_respond_says_the_handoff_line_in_the_customers_form(monkeypatch):
    monkeypatch.delenv("HANDOFF_AUTO_ACCEPT", raising=False)
    transfer = {"name": "handoff.transfer", "args": {"brief": {"escalation_reason": "khach_yeu_cau"}},
                "result": {"ok": True, "data": {"ticket_id": "HT0001"}}}
    state = {"call_id": "fixture", "turn_id": "t2", "tier": "VERIFIED", "honorific": "chị", "now": THURSDAY_22,
             "mode": "speak", "tool_results": [transfer], "draft": {"text": "Dạ em hiểu ạ."}, "messages": []}
    update = await nodes.respond(state, SimpleNamespace(context=HotContext()))
    text = update["reply"]["text"]
    assert text.startswith("Dạ em hiểu ạ. ") and "anh/chị" not in text and "từ 08:00 thứ Sáu" in text


def _update(action, now, created=()):
    args = {"order_id": "OD1", "action": action, "new_variant_sku": "SKU-L"}
    return actions.check("order_update", args, tier="VERIFIED", mode="speak", has_phone=True, quotes={},
                         orders=frozenset({"OD1"}), trusted=frozenset({"SKU-L"}), now=now,
                         intents={"change": True}, created=[{"order_id": o} for o in created])


@pytest.mark.parametrize("action", ["exchange_size", "exchange_product", "return"])
def test_no_exchange_or_return_is_handled_on_a_sunday(action):
    verdict = _update(action, SUNDAY_10)
    assert not verdict.passed and "LN-01" in verdict.reasons[0]
    assert _update(action, THURSDAY_10).passed


def test_on_a_sunday_an_address_change_and_a_change_to_an_order_placed_this_call_still_go():
    address = actions.check("order_update", {"order_id": "OD1", "action": "update_address", "new_address": "Quận 7"},
                            tier="VERIFIED", mode="speak", has_phone=True, quotes={}, orders=frozenset({"OD1"}),
                            now=SUNDAY_10, intents={"change": True})
    assert address.passed
    assert _update("exchange_size", SUNDAY_10, created=["OD1"]).passed


def test_on_a_day_off_no_exchange_or_return_either():
    verdict = _update("return", HOLIDAY_10)
    assert not verdict.passed and "LN-02" in verdict.reasons[0]


def _guard(text, now):
    from ai_agent_service.components.guardrails.hard import GuardInput, check

    return check(GuardInput(text=text, tool_results=(), tier="VERIFIED", now=now))


@pytest.mark.parametrize("said", ["Dạ em chuyển chị sang nhân viên phụ trách ngay ạ, chị chờ em một chút nhé.",
                                  "Dạ em kết nối chị với đồng nghiệp, chị giữ máy giúp em ạ."])
def test_a_transfer_promised_for_now_out_of_hours_is_blocked_in_hours_it_goes(said):
    blocked = _guard(said, THURSDAY_22)
    assert not blocked.passed and "08:00 thứ Sáu 16/10/2026" in blocked.reasons[0]
    assert _guard(said, THURSDAY_10).passed
    # The harness's own closed-hours line passes.
    assert _guard(fallback.bridging("chị", THURSDAY_22), THURSDAY_22).passed


def test_the_safe_line_says_no_information_notes_the_question_and_offers_a_call_back():
    said = fallback.safe_line("NEW", "chị")
    assert "chưa có thông tin" in said and "ghi nhận câu hỏi" in said and said.endswith("?")
    assert not fallback.is_bridging(said)


@pytest.mark.parametrize("state,word", [({"channel": "hotline"}, "gọi lại"), ({"input_mode": "asr_transcript"}, "gọi lại"),
                                        ({"channel": "zalo"}, "nhắn lại"), ({"channel": "web"}, "nhắn lại")])
def test_the_tools_down_line_follows_the_channel(state, word):
    assert word in nodes._tool_down(state)


class _Attempt:
    def __init__(self, said):
        self.said, self.last_spoken = list(said), True


@pytest.mark.parametrize("said,sentence,kept", [
    (["Dạ còn hàng ạ.", "Giá 1.490.000đ.", "Giao trong 2 ngày."], "Mình đặt luôn không ạ?", True),
    (["Dạ còn hàng ạ.", "Mình lấy màu nào ạ?", "Giao trong 2 ngày."], "Mình đặt luôn không ạ?", False),
    (["Dạ còn hàng ạ.", "Giá 1.490.000đ.", "Giao trong 2 ngày."], "Bảo hành 12 tháng.", False),
])
def test_past_three_sentences_only_the_answers_first_question_is_still_said(said, sentence, kept):
    assert nodes._closing_question(sentence, said) is kept


def test_out_of_hours_a_transfer_that_promises_nothing_for_now_goes():
    said = "Dạ em đã chuyển yêu cầu cho nhân viên phụ trách, chị chờ đồng nghiệp phản hồi từ 8 giờ sáng mai nhé."
    assert _guard(said, THURSDAY_22).passed


TRANSFERRED = {"name": "handoff.transfer", "result": {"ok": True, "data": {"ticket_id": "HT0001"}}}


@pytest.mark.parametrize("sentence,results,held", [
    ("Dạ em đã chuyển yêu cầu của anh cho đồng nghiệp phụ trách ạ.", (), True),
    ("Dạ em đã chuyển yêu cầu của anh cho đồng nghiệp phụ trách ạ.", (TRANSFERRED,), False),
    ("Em chuyển anh sang nhân viên phụ trách nhé?", (), False),
    ("Dạ áo còn hàng size M ạ.", (), False),
    ("Dạ em đã chuyển khoản hoàn tiền cho anh ạ.", (), False),
])
def test_a_transfer_is_not_announced_before_the_tool_has_run(sentence, results, held):
    assert nodes._early_bridging(sentence, results) is held


def test_out_of_hours_the_model_never_says_the_transfer_itself():
    said = "Dạ em đã chuyển yêu cầu của anh cho đồng nghiệp phụ trách, đồng nghiệp phản hồi từ 8 giờ sáng mai ạ."
    assert nodes._early_bridging(said, (TRANSFERRED,), THURSDAY_22)
    assert not nodes._early_bridging("Em chuyển anh sang đồng nghiệp nhé?", (), THURSDAY_22)


def test_a_second_transfer_in_the_same_turn_finds_the_first_ticket():
    from ai_agent_service.agents.advisor import transferred
    assert transferred([{"name": "handoff.transfer", "result": {"ok": True, "data": {"ticket_id": "HT0001"}}}], {}) == "HT0001"
    assert transferred([{"name": "handoff.transfer", "result": {"ok": False}}], {}) is None
