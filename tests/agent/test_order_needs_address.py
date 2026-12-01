"""An order is placed only once the customer has said where it goes, and its read-back sounds said, not filled in.

2026-12-01 (web chat): the agent asked for the address, then, in the same reply, read back "địa chỉ giao hàng: chưa cung
cấp địa chỉ" and placed OD600010 on the customer's "ok bạn" to a colour change.
"""
from types import SimpleNamespace

import pytest

from ai_agent_service.components.guardrails import actions, purchase

SKU = "SKU-JK-DWN-M-BE"
QUOTES = {SKU: 1_490_000}


def check(**args):
    order = {"sku": SKU, "price_vnd": 1_490_000, "qty": 1, "payment": "COD", **args}
    return actions.check("order_create", order, tier="VERIFIED", mode="autonomous", has_phone=True,
                         quotes=QUOTES, trusted=frozenset({SKU}))


@pytest.mark.parametrize("address", [None, "", "  ", "chưa cung cấp địa chỉ", "chưa có", "không rõ", "unknown", "-"])
def test_an_order_without_an_address_is_not_placed(address):
    verdict = check(address=address)
    assert not verdict.passed and actions.NO_ADDRESS in verdict.reasons


@pytest.mark.parametrize("address", ["Quận 7, TP.HCM", "12 Võ Văn Ngân, Thủ Đức", "[ADDR_1]"])
def test_an_order_with_an_address_passes(address):
    assert check(address=address).passed


def test_an_order_of_lines_without_an_address_is_not_placed():
    verdict = actions.check("order_create", {"lines": [{"sku": SKU, "qty": 2, "price_vnd": 1_490_000}], "payment": "bank"},
                            tier="VERIFIED", mode="autonomous", has_phone=True, quotes=QUOTES,
                            order_quotes={}, trusted=frozenset({SKU}))
    assert actions.NO_ADDRESS in verdict.reasons


class Vault:
    def put(self, kind, value):
        return value


def context():
    return SimpleNamespace(seen_products=[{"sku": SKU, "name": "Áo phao lông vũ Warmly size M màu be"}], vault=Vault(),
                           self_called="chị", address_as=None, call_id="c", channel="web", turn_id="t",
                           customer_id="x", customer_phone="0900000000")


def test_the_read_back_of_one_item_says_its_price_once_and_the_promotion_by_name():
    record = purchase.draft({"sku": SKU, "qty": 1, "price_vnd": 1_490_000, "payment": "COD", "promo_code": "COD-0",
                             "address": "Quận 7, TP.HCM"}, context(), "2026-10-17")
    question = record["question"]
    assert question == ("Dạ em đọc lại đơn: 1 Áo phao lông vũ Warmly size M màu be, giá 1.490.000đ, thanh toán khi nhận "
                        "hàng, đã áp dụng ưu đãi miễn phí thu hộ COD toàn bộ đơn, giao về Quận 7, TP.HCM, dự kiến nhận "
                        "ngày 17/10/2026. Chị đồng ý để em lên đơn không ạ?")
    for form_word in ("đơn giá", "mã khuyến mãi:", "địa chỉ giao hàng:", "tổng"):
        assert form_word not in question
    assert record["read_back"].startswith("Dạ em đọc lại đơn: 1 Áo phao") and record["read_back"].endswith("17/10/2026.")


def test_the_read_back_of_several_units_says_each_and_the_total():
    record = purchase.draft({"sku": SKU, "qty": 2, "price_vnd": 1_490_000, "payment": "bank",
                             "address": "Quận 7, TP.HCM"}, context())
    assert "2 Áo phao lông vũ Warmly size M màu be, mỗi cái 1.490.000đ, tổng 2.980.000đ, chuyển khoản" in record["question"]
