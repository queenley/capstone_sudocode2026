"""An order of several products: one order.create per line, the basket passed through, COD on the whole order (VC-03),
and a split into two orders only once the customer agreed (QT-01)."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from ai_agent_service.agents.advisor import ActionGuardMiddleware, AgentContext
from ai_agent_service.components.guardrails import actions
from ai_agent_service.mcp.server_base import ToolFailure
from ai_agent_service.mcp.servers import btc, crm

SIX_M = 6_000_000
QUOTES = {"SKU-A": SIX_M, "SKU-B": SIX_M}


@pytest.fixture
def mock_without_database(monkeypatch):
    """btc.call against the organisers' mock in memory: no Postgres, the same arguments and envelope."""
    async def call(name, fn, /, *, idempotency_key=None, **kwargs):
        return btc.unwrap(name, btc.enrich(name, fn(**{k: v for k, v in kwargs.items() if v is not None})))
    monkeypatch.setattr(btc, "call", call)


@pytest.mark.asyncio
async def test_two_purifiers_order_with_the_second_item_discount(mock_without_database):
    on, phone = btc.reference_date(), "0911000201"
    second = btc.mock().pricing_get_quote("SKU-AP-X", on, 1, phone, None, ["SKU-SS-AX40"])
    assert "AIR-2ND-50" in {p["promo_code"] for p in second["applied_promos"]}
    first = await crm.order_create(sku="SKU-SS-AX40", price_vnd=6_490_000, payment="bank", customer_phone=phone,
                                   basket_skus=["SKU-AP-X"], on=on)
    placed = await crm.order_create(sku="SKU-AP-X", price_vnd=second["final_price_vnd"], payment="bank",
                                    customer_phone=phone, basket_skus=["SKU-SS-AX40"], on=on)
    assert first["status"] == placed["status"] == "created"
    assert placed["total_vnd"] == second["final_price_vnd"] < second["list_price_vnd"]
    # Without the basket the mock prices one unit alone: the discounted price is refused.
    with pytest.raises(ToolFailure) as refused:
        await crm.order_create(sku="SKU-AP-X", price_vnd=second["final_price_vnd"], payment="bank",
                               customer_phone=phone, on=on)
    assert refused.value.code == "PRICE_MISMATCH"


def _check(args, placed=(), agent="", customer=""):
    return actions.check("order_create", {"address": "Quận 7, TP.HCM", **args}, tier="VERIFIED", mode="speak", has_phone=True, quotes=QUOTES,
                         trusted=frozenset(QUOTES), placed=placed, last_agent_said=agent, customer_said=customer)


def _line(sku, payment="COD", group=None, order_id="OD1"):
    return {"order_id": order_id, "sku": sku, "qty": 1, "price_vnd": SIX_M, "payment": payment, "order_group": group}


def test_two_six_million_items_on_cod_are_refused():
    verdict = _check({"sku": "SKU-B", "price_vnd": SIX_M, "payment": "COD"}, placed=[_line("SKU-A")])
    assert not verdict.passed and "12.000.000" in verdict.reasons[0] and "tách" in verdict.reasons[0]
    assert _check({"sku": "SKU-B", "price_vnd": SIX_M, "payment": "bank"}, placed=[_line("SKU-A")]).passed
    assert _check({"sku": "SKU-A", "price_vnd": SIX_M, "payment": "COD"}).passed


def test_a_split_order_is_checked_on_its_own_and_its_agreement_is_the_read_back():
    # 2026-11-27: the word "tách" is no longer asked for; each half is read back as a split order and placed on a yes.
    line = {"sku": "SKU-A", "price_vnd": SIX_M, "payment": "COD", "order_group": "1"}
    assert _check(line, customer="ok em").passed
    asked = "Dạ đơn trên 10 triệu không COD được, anh có muốn em tách thành hai đơn không ạ?"
    assert _check(line, agent=asked, customer="ừ được em").passed
    # The second order of the split: the call already has a group, each order is checked on its own.
    second = {"sku": "SKU-B", "price_vnd": SIX_M, "payment": "COD", "order_group": "2"}
    assert _check(second, placed=[_line("SKU-A", group="1")]).passed
    same = {**second, "order_group": "1"}
    assert "Đơn tách 1" in _check(same, placed=[_line("SKU-A", group="1")]).reasons[0]


def test_the_same_sku_in_the_other_half_of_a_split_is_not_a_repeated_order():
    # Upstream's guard books a product once a call; a split (QT-01) of two units of one sku is two orders.
    first = _line("SKU-A", group="1")
    created = [{"order_id": "OD1", "sku": "SKU-A"}]
    other_half = {"sku": "SKU-A", "price_vnd": SIX_M, "payment": "COD", "order_group": "2", "address": "Quận 7, TP.HCM"}
    assert actions.check("order_create", other_half, tier="VERIFIED", mode="speak", has_phone=True, quotes=QUOTES,
                         trusted=frozenset(QUOTES), placed=[first], created=created).passed
    repeat = {"sku": "SKU-A", "price_vnd": SIX_M, "payment": "COD"}
    refused = actions.check("order_create", repeat, tier="VERIFIED", mode="speak", has_phone=True, quotes=QUOTES,
                            trusted=frozenset(QUOTES), placed=[first], created=created)
    assert not refused.passed and "đã tạo trong cuộc này" in refused.reasons[0]


@pytest.mark.asyncio
async def test_the_guard_counts_a_line_placed_earlier_in_the_same_run():
    earlier = AIMessage(content="", tool_calls=[{"id": "c1", "name": "order_create",
                                                 "args": {"sku": "SKU-A", "price_vnd": SIX_M, "payment": "COD"}}])
    answer = ToolMessage(name="order_create", tool_call_id="c1",
                         content=json.dumps({"ok": True, "data": {"order_id": "OD600001", "status": "created"}}))
    context = AgentContext(call_id="test", tier="VERIFIED", customer_phone="0911000202", quotes=QUOTES)
    call = {"id": "c2", "name": "order_create", "args": {"sku": "SKU-B", "price_vnd": SIX_M, "payment": "COD"}}
    request = SimpleNamespace(tool_call=call, runtime=SimpleNamespace(context=context),
                              state={"messages": [earlier, answer]})
    handler = AsyncMock()
    result = await ActionGuardMiddleware().awrap_tool_call(request, handler)
    assert result.additional_kwargs["blocked_by"] == "guardrail" and "12.000.000" in json.loads(result.content)["error"]["message"]
    handler.assert_not_awaited()
    # Lines seen twice (state and an earlier turn) count once.
    assert len(actions.placed_lines([{"name": "order.create", "args": call["args"],
                                      "result": {"ok": True, "data": {"order_id": "OD9"}}}] * 2)) == 1


def test_a_cod_basket_above_the_limit_is_split_evenly_keeping_the_quoted_unit_prices():
    one, two = actions.cod_split([("SKU-SS-AX40", 3_245_000), ("SKU-AP-PRO", 7_690_000)])
    assert one == [("SKU-AP-PRO", 7_690_000)] and two == [("SKU-SS-AX40", 3_245_000)]
    assert actions.cod_split([("SKU-A", SIX_M), ("SKU-B", 3_000_000)]) is None  # fits one COD order
    assert actions.cod_split([("SKU-A", 11_000_000), ("SKU-B", 1_000_000)]) is None  # no two orders hold it
    one, two = actions.cod_split([("A", 5_000_000), ("B", 4_000_000), ("C", 3_000_000)])
    assert (one, two) == ([("A", 5_000_000)], [("B", 4_000_000), ("C", 3_000_000)])  # 5 | 7: the most even split


class _Tool:
    def __init__(self, name, answer):
        self.name, self.answer, self.calls = name, answer, []

    async def ainvoke(self, call):
        self.calls.append(call["args"])
        return ToolMessage(name=self.name, tool_call_id=call["id"], content=json.dumps(self.answer(call["args"])))


class _PassGuard:
    async def awrap_tool_call(self, request, handler):
        return await handler(request)


def _split_request(context, call_id="s1"):
    call = {"id": call_id, "name": "order_split_cod",
            "args": {"lines": [{"sku": "SKU-AP-PRO", "qty": 1}, {"sku": "SKU-SS-AX40", "qty": 1}],
                     "address": "Ninh Kiều, Cần Thơ"}}
    return SimpleNamespace(tool_call=call, runtime=SimpleNamespace(context=context), state={"messages": []})


def _split_context(agreed):
    async def judge(kind, payload):
        return agreed
    basket = {"SKU-AP-PRO|SKU-SS-AX40": [["SKU-AP-PRO", 7_690_000], ["SKU-SS-AX40", 3_245_000]]}
    return AgentContext(call_id="test", tier="VERIFIED", customer_phone="0911000202",
                        quotes={"SKU-AP-PRO": 7_690_000, "SKU-SS-AX40": 6_490_000}, order_quotes=basket, judge=judge)


@pytest.mark.asyncio
async def test_a_split_is_read_back_as_two_orders_before_anything_is_placed():
    numbers = iter(["OD1", "OD2"])
    create = _Tool("order_create", lambda args: {"ok": True, "data": {"order_id": next(numbers), "status": "created"}})
    guard = ActionGuardMiddleware([create], _PassGuard())
    result = await guard.awrap_tool_call(_split_request(_split_context(False)), AsyncMock())
    envelope = json.loads(result.content)
    assert envelope["error"]["code"] == "CONFIRMATION_REQUIRED" and not create.calls
    assert [o["total_vnd"] for o in envelope["error"]["details"]["orders"]] == [7_690_000, 3_245_000]
    assert "đơn 1 gồm" in envelope["error"]["message"] and "đơn 2 gồm" in envelope["error"]["message"]


@pytest.mark.asyncio
async def test_on_the_customers_yes_both_orders_are_placed_with_the_basket_prices():
    numbers = iter(["OD1", "OD2"])
    create = _Tool("order_create", lambda args: {"ok": True, "data": {"order_id": next(numbers), "status": "created"}})
    context = _split_context(True)
    result = await ActionGuardMiddleware([create], _PassGuard()).awrap_tool_call(_split_request(context), AsyncMock())
    envelope = json.loads(result.content)
    assert envelope["ok"] and [o["order_id"] for o in envelope["data"]["orders"]] == ["OD1", "OD2"]
    first, second = create.calls
    assert (first["sku"], first["price_vnd"], first["order_group"], first["basket_skus"]) == \
        ("SKU-AP-PRO", 7_690_000, "1", ["SKU-SS-AX40"])
    # The second machine at its price beside the first (QT-01), not the one-machine quote.
    assert (second["sku"], second["price_vnd"], second["order_group"]) == ("SKU-SS-AX40", 3_245_000, "2")
    assert first["payment"] == second["payment"] == "COD" and "split" not in context.consent
    # The trace records the two organisers' calls, not the team's tool.
    from ai_agent_service.agents.advisor import tool_results_of
    asked = AIMessage(content="", tool_calls=[{"id": "s1", "name": "order_split_cod", "args": {}}])
    assert [r["name"] for r in tool_results_of([asked, result])] == ["order.create", "order.create"]


@pytest.mark.asyncio
async def test_a_split_placed_on_a_yes_the_customer_gave_before_the_read_back_is_read_back_once():
    numbers = iter(["OD1", "OD2"])
    create = _Tool("order_create", lambda args: {"ok": True, "data": {"order_id": next(numbers), "status": "created"}})
    context = _split_context(True)
    await ActionGuardMiddleware([create], _PassGuard()).awrap_tool_call(_split_request(context), AsyncMock())
    line = context.consent["read_back"]
    assert line.startswith("Dạ em đọc lại hai đơn tách") and "đơn 1 gồm" in line and "đơn 2 gồm" in line
    # Heard already (both totals in the agent's last words): not read a second time.
    from dataclasses import replace
    context = replace(_split_context(True), consent={},
                      last_agent_said="Dạ đơn 1 là 7.690.000đ, đơn 2 là 3.245.000đ, chị đồng ý em lên đơn nhé?")
    numbers = iter(["OD3", "OD4"])
    await ActionGuardMiddleware([create], _PassGuard()).awrap_tool_call(_split_request(context), AsyncMock())
    assert "read_back" not in context.consent


@pytest.mark.asyncio
async def test_the_two_orders_are_read_back_in_one_sentence_without_repeating_what_they_share():
    context = _split_context(False)
    result = await ActionGuardMiddleware([_Tool("order_create", dict)], _PassGuard()).awrap_tool_call(
        _split_request(context), AsyncMock())
    message = json.loads(result.content)["error"]["message"]
    assert "đi cùng" not in message and message.count("<ADDR_") == 1 and message.count("thanh toán khi nhận") == 1
    assert "7.690.000đ" in message and "3.245.000đ" in message and "tổng cả giỏ 10.935.000đ" in message
