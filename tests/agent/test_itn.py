"""Spoken numbers to written (components/intake/itn.py), as a recogniser hands them over: no punctuation."""
from datetime import datetime

import pytest

from ai_agent_service.components.intake import itn

NOW = datetime(2026, 1, 1)


@pytest.mark.parametrize("said, written", [
    ("bốn triệu tám", "4.800.000đ"),
    ("hai trăm bốn chín k", "249.000đ"),
    ("một củ hai", "1.200.000đ"),
    ("hai triệu rưỡi", "2.500.000đ"),
    ("năm triệu hai trăm nghìn", "5.200.000đ"),
    ("hai triệu không trăm năm mươi nghìn", "2.050.000đ"),
])
def test_money(said, written):
    assert itn.normalise(said, NOW) == written


@pytest.mark.parametrize("said, written", [
    # 2026-12-01: a height and a weight said for a size, written as a size chart writes them.
    ("chiều cao một mét sáu về cân nặng sáu mươi ký vòng ngực thì free size",
     "chiều cao 1m6 về cân nặng 60kg vòng ngực thì free size"),
    ("em cao một mét bảy hai nặng năm mươi lăm cân", "em cao 1m72 nặng 55kg"),
    ("chị cao một mét rưỡi", "chị cao 1m5"),
    ("mua hai ký táo", "mua 2kg táo"),
    # A length beside no height nor weight stays as said: "1m5" would read as 1.500.000đ.
    ("dây một mét năm", "dây 1 mét năm"),
])
def test_height_and_weight(said, written):
    assert itn.normalise(said, NOW) == written


@pytest.mark.parametrize("text, money", [
    ("em cao 1m6 nặng 60kg", []),
    ("chiều cao 1m72", []),
    ("1m6 60kg mặc size gì", []),
    ("giá 1m6 thôi", [1_600_000]),
    ("áo này 1m2 hả em", [1_200_000]),
])
def test_a_height_is_not_money(text, money):
    assert itn.amounts(text) == money


@pytest.mark.parametrize("said, written", [
    ("số không chín tám bốn một hai ba bốn năm sáu", "số 0984123456"),
    ("số của anh là không chín một bảy hai hai ba bốn năm sáu", "số của anh là 0917223456"),
    ("hai không hai sáu", "2026"),
    ("mã ô đê ba trăm mười hai nghìn bốn trăm năm mươi sáu", "mã OD312456"),
])
def test_digit_strings_and_order_codes(said, written):
    assert itn.normalise(said, NOW) == written


@pytest.mark.parametrize("said, written", [
    # Found by the ASR evaluation (the ASR evaluation): "không" after a number was read as a zero.
    ("chỗ khác là bốn triệu tám không biết có giảm được không", "chỗ khác là 4.800.000đ không biết có giảm được không"),
    ("giá năm triệu hai không em", "giá 5.200.000đ không em"),
    ("còn năm triệu không", "còn 5.000.000đ không"),
    ("hai triệu rưỡi không chị", "2.500.000đ không chị"),
    ("còn tám không em", "còn 8 không em"),
    # "mốt" only counts ("bốn mốt" is 41): never a digit of a phone number.
    ("size bốn mốt không em", "size 41 không em"),
    # Before the number, as before.
    ("không năm triệu đâu", "không 5.000.000đ đâu"),
    # With punctuation the run already ended at the comma.
    ("bốn triệu tám, không biết", "4.800.000đ, không biết"),
])
def test_khong_around_a_number_asks_or_negates(said, written):
    assert itn.normalise(said, NOW) == written


THURSDAY = datetime(2026, 10, 15, 10, 0)  # the organisers' day
SUNDAY = datetime(2026, 10, 18, 10, 0)


@pytest.mark.parametrize("said, now, written", [
    # A day alone gets its weekday, so a Sunday reads as one.
    ("gọi lại ngày kia nhé", THURSDAY, "gọi lại ngày kia (thứ Bảy 17/10/2026) nhé"),
    ("chủ nhật em gọi", THURSDAY, "chủ nhật (Chủ nhật 18/10/2026) em gọi"),
    # "thứ bảy này" on a Sunday is the coming Saturday, not yesterday.
    ("thứ bảy này nhé", SUNDAY, "thứ bảy này (thứ Bảy 24/10/2026) nhé"),
    ("chủ nhật này", SUNDAY, "chủ nhật này (Chủ nhật 18/10/2026)"),
    ("tối thứ bảy này 8 giờ", SUNDAY, "tối thứ bảy này 8 giờ (2026-10-24T20:00)"),
    # Weekend and start of the week: the two days.
    ("cuối tuần gọi lại", THURSDAY, "cuối tuần (thứ Bảy 17/10/2026 – Chủ nhật 18/10/2026) gọi lại"),
    ("cuối tuần này", SUNDAY, "cuối tuần này (Chủ nhật 18/10/2026)"),
    ("cuối tuần sau", THURSDAY, "cuối tuần sau (thứ Bảy 24/10/2026 – Chủ nhật 25/10/2026)"),
    ("đầu tuần sau", THURSDAY, "đầu tuần sau (thứ Hai 19/10/2026 – thứ Ba 20/10/2026)"),
    ("đầu tuần", THURSDAY, "đầu tuần (thứ Hai 19/10/2026 – thứ Ba 20/10/2026)"),
    ("8 giờ tối cuối tuần", THURSDAY, "8 giờ tối cuối tuần (thứ Bảy 17/10/2026 – Chủ nhật 18/10/2026)"),
    # A numbered day: this month's when still ahead, next month's when long past, none when just past.
    ("giao ngày 18 nhé", THURSDAY, "giao ngày 18 (Chủ nhật 18/10/2026) nhé"),
    ("ngày 5", THURSDAY, "ngày 5 (thứ Năm 05/11/2026)"),
    ("đặt ngày 10", THURSDAY, "đặt ngày 10"),
    ("ngày 26 tháng 10", THURSDAY, "ngày 26 tháng 10 (thứ Hai 26/10/2026)"),
    ("ngày 1/1/2027", THURSDAY, "ngày 1/1/2027 (thứ Sáu 01/01/2027)"),
    ("8 giờ tối ngày 18", THURSDAY, "8 giờ tối ngày 18 (2026-10-18T20:00)"),
    ("ngày 31 tháng 11", THURSDAY, "ngày 31 tháng 11"),
    ("ngày 4 tháng 2 năm 20400", THURSDAY, "ngày 4 tháng 2 năm 20400"),
    # Not days: twice a day, a trip's length.
    ("uống ngày 2 lần", THURSDAY, "uống ngày 2 lần"),
    ("3 ngày 2 đêm", THURSDAY, "3 ngày 2 đêm"),
])
def test_days_get_their_date_and_weekday(said, now, written):
    assert itn.normalise(said, now) == written


def test_amounts_reads_spoken_and_written_money():
    assert itn.amounts("giá năm triệu hai không em, bên kia 4.890.000đ") == [5_200_000, 4_890_000]
