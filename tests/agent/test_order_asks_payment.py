"""Production does not choose COD for the customer, and an order placed in a chat can be read back in that chat.

2026-12-13 (web chat): the agent placed an order "thanh toán khi nhận hàng" the customer never chose, then answered
"vậy đơn hàng của tôi" with a request to confirm their identity: a new customer is UNKNOWN, and order_status refused.
"""
import pytest

from ai_agent_service.agents import advisor
from ai_agent_service.components.guardrails import actions
from ai_agent_service.components.intake.text import plain

SKU = "SKU-AP-Y"
QUOTES = {SKU: 5_200_000}


def check(payment_chosen):
    order = {"sku": SKU, "price_vnd": 5_200_000, "qty": 1, "payment": "COD", "address": "Bình Thạnh, TP.HCM"}
    return actions.check("order_create", order, tier="UNKNOWN", mode="autonomous", has_phone=True, quotes=QUOTES,
                         trusted=frozenset({SKU}), payment_chosen=payment_chosen)


def test_an_order_waits_until_the_customer_chose_how_to_pay():
    verdict = check(False)
    assert not verdict.passed and actions.NO_PAYMENT in verdict.reasons
    assert check(True).passed
    assert check(None).passed  # not enforced: the evaluation's COD


@pytest.mark.parametrize("said, chosen", [
    ("COD nhé", True), ("ship cod", True), ("trả tiền mặt khi nhận", True), ("ck nha", True), ("chuyển khoản", True),
    ("momo được không", True), ("Ngân, 0912345678, quận Bình Thạnh, HCM", False), ("ok đặt đi", False),
])
def test_the_ways_customers_say_how_they_pay(said, chosen):
    assert bool(actions.PAYMENT_WORDS.search(plain(said))) is chosen


def test_production_asks_and_the_evaluation_keeps_cod(monkeypatch):
    monkeypatch.delenv("ORDER_ASK_PAYMENT", raising=False)
    assert advisor.asks_payment()
    context = advisor.AgentContext(call_id="c", lane="NEW", tier="UNKNOWN", channel="web", phase="turn",
                                   customer_said="Ngân, 0912345678, Bình Thạnh")
    assert advisor._payment_chosen(context) is False
    assert advisor._payment_chosen(advisor.AgentContext(**{**context.__dict__, "payment_said": "bank"})) is True
    _, turn, _ = advisor.prompt_parts(context)
    assert advisor.PAYMENT_ASK_NOTE.strip() in turn
    monkeypatch.setenv("ORDER_ASK_PAYMENT", "0")
    assert advisor._payment_chosen(context) is None
    _, turn, _ = advisor.prompt_parts(context)
    assert advisor.PAYMENT_COD_NOTE.strip() in turn


def test_an_order_placed_in_this_call_can_be_read_back_by_a_new_customer():
    created = [{"order_id": "OD600001", "sku": SKU}]
    assert actions.check("order_status", {"order_id": "OD600001"}, tier="UNKNOWN", mode="autonomous", has_phone=True,
                         quotes={}, created=created).passed
    other = actions.check("order_status", {"order_id": "OD600002"}, tier="UNKNOWN", mode="autonomous", has_phone=True,
                          quotes={}, created=created)
    assert not other.passed


def test_the_evaluation_cli_keeps_cod_by_default(monkeypatch):
    from ai_agent_service.pipeline.eval import cli

    monkeypatch.delenv("ORDER_ASK_PAYMENT", raising=False)
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    import os
    assert os.environ.get("ORDER_ASK_PAYMENT") == "0"
