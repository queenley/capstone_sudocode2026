"""The order a turn placed, as the customer must hear it (components/guardrails/hard.py ``order_followup``).

The code, how it is paid and, for a COD order over 2.000.000đ, that a member of staff calls to confirm it
(VC, QT-COD): whatever the model left out of its answer, the harness says in one sentence after it.
"""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage

from ai_agent_service.components.guardrails.hard import order_followup
from ai_agent_service.pipeline.hot import nodes
from ai_agent_service.pipeline.hot.state import HotContext


def placed(order_id="OD600001", payment="COD", call=False, ok=True):
    return {"name": "order.create", "args": {"payment": payment, "sku": "AP-X"},
            "result": {"ok": ok, "data": {"order_id": order_id, "status": "created", "total_vnd": 3_290_000,
                                          "needs_confirmation_call": call}}}


def test_an_answer_that_says_it_all_gets_nothing():
    said = "Dạ em đã tạo đơn OD600001, thanh toán khi nhận hàng, nhân viên sẽ gọi xác nhận trước khi giao ạ."
    assert order_followup(said, [placed(call=True)]) is None


def test_the_staff_call_is_said_when_the_model_left_it_out():
    said = "Dạ em đã tạo đơn OD600001 thanh toán COD, giao trong 2 ngày ạ."
    assert order_followup(said, [placed(call=True)]) == (
        "Dạ vì đơn thanh toán khi nhận hàng trên 2 triệu, nhân viên bên em sẽ gọi xác nhận trong vòng 4 giờ làm việc trước khi giao ạ.")


def test_code_and_payment_are_said_when_missing():
    assert order_followup("Dạ em lên đơn rồi ạ, giao trong 2 ngày.", [placed(payment="bank")]) == (
        "Dạ đơn OD600001 đã được tạo, thanh toán chuyển khoản ạ.")


def test_no_staff_call_under_two_million_or_when_not_cod():
    said = "Dạ em đã tạo đơn OD600001, thanh toán khi nhận hàng ạ."
    assert order_followup(said, [placed(call=False)]) is None


def test_a_failed_or_other_tool_says_nothing():
    assert order_followup("Dạ em chưa tạo được đơn ạ.", [placed(ok=False)]) is None
    assert order_followup("Dạ em hẹn gọi lại rồi ạ.", [{"name": "schedule.callback", "result": {"ok": True, "data": {}}}]) is None


def test_two_orders_split_each_get_their_line():
    said = "Dạ em đã tách hai đơn, thanh toán khi nhận hàng ạ."
    assert order_followup(said, [placed("OD600001", call=True), placed("OD600002")]) == (
        "Dạ đơn OD600001 đã được tạo ạ. Dạ vì đơn OD600001 thanh toán khi nhận hàng trên 2 triệu, nhân viên bên em "
        "sẽ gọi xác nhận trong vòng 4 giờ làm việc trước khi giao ạ. Dạ đơn OD600002 đã được tạo ạ.")


@pytest.mark.asyncio
async def test_respond_says_the_followup_after_the_answer():
    state = {"call_id": "fixture", "turn_id": "t3", "turn_no": 3, "tier": "UNKNOWN", "lane": "NEW", "channel": "web",
             "now": datetime(2026, 10, 15, 10, tzinfo=timezone.utc), "mode": "speak",
             "messages": [HumanMessage(content="Đặt luôn cho chị", id="c3")],
             "draft": {"text": "Dạ em đã tạo đơn OD600001, giao trong 2 ngày ạ."},
             "tool_results": [placed(call=True)]}
    update = await nodes.respond(state, SimpleNamespace(context=HotContext()))
    assert update["reply"]["text"] == (
        "Dạ em đã tạo đơn OD600001, giao trong 2 ngày ạ. Dạ đơn OD600001 thanh toán khi nhận hàng (COD) ạ. "
        "Dạ vì đơn thanh toán khi nhận hàng trên 2 triệu, nhân viên bên em sẽ gọi xác nhận trong vòng 4 giờ làm việc trước khi giao ạ.")
