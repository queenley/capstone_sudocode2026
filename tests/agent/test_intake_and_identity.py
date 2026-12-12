"""Intake (``docs/design.md`` 4.1) and identity resolution (4.2): no model, no database."""

from datetime import datetime

import pytest

from ai_agent_service.components.identity import resolver
from ai_agent_service.components.intake import itn, pii, text

REFERENCE_DAY = datetime(2026, 10, 15, 10)


@pytest.mark.parametrize("said", [
    "0901234567", "090 123 4567", "0901.234.567", "0901-234-567", "+84 90 123 4567", "+84901234567",
])
def test_phone_numbers_become_tokens_however_they_are_written(said):
    vault = pii.Vault()
    assert pii.tokenise(f"số của anh là {said} nhé", vault) == "số của anh là <PHONE_1> nhé"
    assert vault.values("PHONE") == ["0901234567"]
    assert resolver.phones_in(said) == ["0901234567"]


@pytest.mark.parametrize("amount", ["500.000.000đ", "18.990.000đ", "2.500.000 đồng"])
def test_grouped_amounts_are_money_not_phone_numbers(amount):
    vault = pii.Vault()
    assert pii.tokenise(f"giá {amount}", vault) == f"giá {amount}"
    assert vault.entries == {}


def test_vault_reveals_phones_to_the_customer_and_last_four_to_staff():
    vault = pii.Vault()
    said = pii.tokenise("anh 0901234567, CCCD 012345678901", vault)
    assert said == "anh <PHONE_1>, CCCD <CCCD_1>"
    assert pii.detokenize(said, vault) == "anh 0901234567, CCCD ****8901"
    assert pii.detokenize(said, vault, reveal_phone=False) == "anh ****4567, CCCD ****8901"
    # The same value twice keeps its token; a token from another call is a leak.
    assert pii.tokenise("0901234567", vault) == "<PHONE_1>"
    assert pii.unknown_tokens("<PHONE_1> <PHONE_7>", vault) == ["<PHONE_7>"]


def test_the_customer_hears_a_whole_phone_number_only_where_a_sentence_confirms_the_delivery():
    vault = pii.Vault()
    reply = pii.tokenise("Dạ có phải anh dùng số 0901234876 không ạ? Em giao về số 0901234876 nhé. CCCD 012345678901.", vault)
    assert pii.for_customer(reply, vault) == ("Dạ có phải anh dùng số *******876 không ạ? "
                                              "Em giao về số 0901234876 nhé. CCCD ****8901.")
    assert pii.for_customer(pii.tokenise("Người nhận: 0901234876", vault), vault) == "Người nhận: 0901234876"
    # Staff screens keep their own rule.
    assert pii.detokenize(reply, vault, reveal_phone=False).startswith("Dạ có phải anh dùng số ****4876")


def test_mask_keeps_the_last_four_digits_for_logs():
    assert pii.mask("gọi 0901234567") == "gọi ******4567"


def test_text_clean_expands_teencode_and_drops_invisible_characters():
    assert text.clean("sp này  ko​ có màu đen à") == ("sản phẩm này không có màu đen à", True)
    assert text.plain("Điện thoại") == "dien thoai"


@pytest.mark.parametrize("said,amount", [
    ("ngân sách mười tám triệu", 18_000_000),
    ("hai triệu rưỡi", 2_500_000),
    ("tầm 18tr", 18_000_000),
])
def test_spoken_amounts_are_normalised(said, amount):
    assert [span.value for span in itn.money_spans(itn.normalise(said, REFERENCE_DAY))] == [amount]


@pytest.mark.parametrize("typed,written,amounts", [
    # A lone "k" after a number is thousands, not "không": the teencode pass ran first and made it 490.
    ("hai trăm bốn chín k", "249.000đ", [249_000]),
    ("bốn chín k thôi", "49.000đ thôi", [49_000]),
    ("giá 249 k không em", "giá 249 k không em", [249_000]),
    ("hai tram bon chin k", "249.000đ", [249_000]),
    # After a size, a colour, a count, or with no number at all, it still asks.
    ("có size 40 k", "có size 40 không", []),
    ("còn màu 2 k", "còn màu 2 không", []),
    ("con 2 cai k", "con 2 cai không", []),
    ("năm k", "năm không", []),
    ("sp nay co ship k", "sản phẩm nay co ship không", []),
])
def test_k_after_a_number_is_thousands(typed, written, amounts):
    said = itn.normalise(text.clean(typed)[0], REFERENCE_DAY)
    assert said == written
    assert [span.value for span in itn.money_spans(said)] == amounts


@pytest.mark.parametrize("typed,written", [
    ("bon trieu tam", "4.800.000đ"),
    ("muoi lam trieu", "15.000.000đ"),
    ("ba tram nam muoi nghin", "350.000đ"),
    ("duoi muoi lam cu", "duoi 15.000.000đ"),
    ("tam tram nghin", "800.000đ"),
    ("5 trăm nghìn", "500.000đ"),
    ("2 trieu", "2 triệu"),
    # "ngan sach" is ngân sách, not a thousand; "tam" before a digit is tầm (about), not eight.
    ("ngan sach nam trieu", "ngan sach 5.000.000đ"),
    ("tam nam trieu", "tam 5.000.000đ"),
    ("tam bon trieu ruoi", "tam 4.500.000đ"),
    # No scale, no money: "nam" is a year, "nguoi" a count.
    ("bao hanh 2 nam", "bao hanh 2 nam"),
    ("nha co 5 nguoi", "nha co 5 nguoi"),
])
def test_amounts_typed_without_diacritics(typed, written):
    assert itn.normalise(text.clean(typed)[0], REFERENCE_DAY) == written


def test_confirmation_answers():
    assert resolver.confirms("dạ đúng rồi") is True
    assert resolver.confirms("không phải") is False


@pytest.mark.parametrize("typed, plain_text", [
    ("e mún mua máy lọc, nhà có bé", "e muốn mua máy lọc, nhà có bé"),
    ("thui để a hỏi vk đã, hnay bận wá", "thôi để a hỏi vợ đã, hôm nay bận quá"),
    ("ko bít còn hàng ko", "không biết còn hàng không"),
])
def test_common_chat_spellings_become_plain_vietnamese(typed, plain_text):
    from ai_agent_service.components.intake.text import clean
    cleaned, changed = clean(typed)
    assert cleaned == plain_text and changed


def test_ambiguous_shorthand_is_left_for_the_reader():
    from ai_agent_service.components.intake.text import clean
    # "ck" is chồng or chuyển khoản, "a" anh or ạ: rewriting either would put words in the customer's mouth.
    assert clean("thanh toán ck nhé a")[0] == "thanh toán ck nhé a"
