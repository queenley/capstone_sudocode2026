"""Once a customer wants to buy, every turn tells the advisor the order's next step.

2026-12-13 (web chat, call 175): an address and "tôi muốn thanh toán chuyển khoản" were answered with "Dạ em đã ghi
nhận…" and no order_create; the order was placed only when the customer asked "giờ tôi phải làm gì tiếp theo".
"""
import pytest

from ai_agent_service.components.intake.text import plain
from ai_agent_service.pipeline.hot import call_state

READY = dict(wanted=True, sku="SKU-AP-PRO", has_phone=True, has_address=True, payment="bank", needs_payment=True,
             placed=False, awaiting_yes=False)


def test_a_ready_order_is_placed_this_turn():
    step = call_state.order_step(**READY)
    assert "gọi order_create ngay" in step and "SKU-AP-PRO" in step


@pytest.mark.parametrize("change, missing", [
    ({"has_phone": False}, "số điện thoại"), ({"has_address": False}, "địa chỉ"), ({"payment": None}, "thanh toán"),
])
def test_what_is_missing_is_asked_for(change, missing):
    step = call_state.order_step(**{**READY, **change})
    assert missing in step and "order_create" not in step


def test_the_evaluation_does_not_wait_for_a_payment():
    assert "gọi order_create ngay" in call_state.order_step(**{**READY, "payment": None, "needs_payment": False})


@pytest.mark.parametrize("change", [{"wanted": False}, {"placed": True}, {"awaiting_yes": True}, {"sku": None}])
def test_nothing_to_say(change):
    assert call_state.order_step(**{**READY, **change}) is None


@pytest.mark.parametrize("said, wants", [
    ("ok đặt đó giúp tôi", True), ("chốt cái này nha", True), ("mua luôn", True), ("lấy cái này nhé", True),
    ("dat hang giup minh", True), ("áo cho mùa đông loại nào ấm", False), ("có đạt chuẩn không", False),
    ("giá bao nhiêu", False),
])
def test_wanting_to_buy(said, wants):
    text = said.lower()
    found = bool(call_state.WANTS.search(text) or call_state.WANTS_PLAIN.search(plain(text)))
    assert found is wants


@pytest.mark.parametrize("said, sure", [
    ("A43, tổ 1, Phước Thắng, Long Điền, Hồ chí minh, tôi muốn thanh toán chuyển khoản", True),
    ("quận Bình Thạnh, HCM", True), ("giao về 12 Nguyễn Huệ, Q1", None), ("ok đặt đó giúp tôi", None),
])
def test_an_address_the_rules_may_not_read(said, sure):
    found = True if call_state.PLACE_WORDS.search(plain(said.lower())) else None
    assert found is sure


def test_an_unsure_address_leaves_the_advisor_to_decide():
    step = call_state.order_step(**{**READY, "has_address": None})
    assert "Khách đã nói địa chỉ nhận trong cuộc thì lượt này gọi order_create ngay" in step
    step = call_state.order_step(**{**READY, "has_address": None, "has_phone": False})
    assert "địa chỉ nhận nếu khách chưa nói" in step


@pytest.mark.parametrize("said, address, left", [
    ("giao về 88 Lê Lợi, Hải Châu, Đà Nẵng, COD", "88 Lê Lợi, Hải Châu, Đà Nẵng", "giao về <ADDR_1>, COD"),
    ("giao về 12 Bàn Cờ, Q3, CK nha", "12 Bàn Cờ, Q3", "giao về <ADDR_1>, CK nha"),
    ("giao về 7 Cổ Loa, Hải Bối, Hà Nội", "7 Cổ Loa, Hải Bối, Hà Nội", "giao về <ADDR_1>"),
])
def test_the_way_to_pay_is_not_masked_into_the_address(said, address, left):
    """2026-12-13: "…, Đà Nẵng, COD" became one ADDR token, the payment was never seen, and COD was asked again."""
    from ai_agent_service.components.intake import pii

    vault = pii.Vault()
    assert pii.tokenise(said, vault) == left
    assert vault.entries == {"<ADDR_1>": ("ADDR", address)}
