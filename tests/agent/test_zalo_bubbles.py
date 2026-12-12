"""A reply goes to Zalo as a few short messages, split as the web chat shows it (apps/web/unit/bubbles.spec.ts)."""

import asyncio

from ai_agent_service.runtime import zalo


def test_sentences_end_before_a_capital_not_inside_prices_or_abbreviations():
    assert zalo.sentences("Dạ có ạ. Máy giá 1.490.000đ, giao về TP. HCM. Mình đặt không ạ?") == [
        "Dạ có ạ.", "Máy giá 1.490.000đ, giao về TP. HCM.", "Mình đặt không ạ?"]
    assert zalo.sentences("Thanh toán COD. Mã đơn OD600010.") == ["Thanh toán COD.", "Mã đơn OD600010."]
    assert zalo.sentences("Giao về Q. 7 ạ.") == ["Giao về Q. 7 ạ."]


def test_a_short_reply_is_one_message():
    assert zalo.bubbles("Dạ còn hàng ạ. Mình đặt không ạ?") == ["Dạ còn hàng ạ. Mình đặt không ạ?"]
    assert zalo.bubbles("") == []


def test_a_long_reply_is_several_messages_a_closing_question_apart_no_sentence_cut():
    reply = ("Dạ máy lọc không khí AirPro 300 hợp phòng 25m² ạ, lọc được bụi mịn PM2.5 và khử mùi. "
             "Giá hiện tại là 3.290.000đ, đang có ưu đãi miễn phí thu hộ COD. "
             "Bên em giao trong 2 ngày ở nội thành. "
             "Mình muốn em lên đơn luôn không ạ?")
    parts = zalo.bubbles(reply)
    assert len(parts) > 1
    assert " ".join(parts) == reply
    assert parts[-1] == "Mình muốn em lên đơn luôn không ạ?"
    assert all(len(p) <= zalo.BUBBLE_CHARS for p in parts[:-1])


def test_a_blank_line_starts_a_message_and_a_short_list_stays_one():
    assert zalo.bubbles("Dạ em chào anh.\n\nEm gửi mã QR bên dưới ạ.") == ["Dạ em chào anh.", "Em gửi mã QR bên dưới ạ."]
    assert zalo.bubbles("Bên em có 2 mẫu:\n- AirPure Pro\n- AirPure Y") == ["Bên em có 2 mẫu:\n- AirPure Pro\n- AirPure Y"]


def _sent(monkeypatch, fail_at: int | None = None) -> list[str]:
    sent: list[str] = []

    async def send(user_id, text, conversation_id=None):
        sent.append(text)
        return {"status": "failed" if len(sent) == fail_at else "sent", "error": None}

    async def no_pause(_seconds):
        return None

    monkeypatch.setattr(zalo, "send", send)
    monkeypatch.setattr(zalo.asyncio, "sleep", no_pause)
    return sent


def test_the_reply_goes_message_by_message_in_order_with_the_links_last(monkeypatch):
    sent = _sent(monkeypatch)
    reply = "Dạ " + "máy này lọc tốt bụi mịn và khử mùi, " * 5 + "rất hợp phòng ngủ ạ. Mình muốn em lên đơn luôn không ạ?"
    links = "\n\nXem sản phẩm:\n• AirPure Pro – 5.200.000đ\n  http://localhost:3000/san-pham/SKU-AP-PRO"
    result = asyncio.run(zalo.send_reply("u1", reply, links, "c1"))
    assert result["status"] == "sent"
    assert sent[:-1] == zalo.bubbles(reply) and len(sent) >= 3
    assert sent[-1] == links.strip()


def test_a_message_that_fails_stops_the_rest(monkeypatch):
    sent = _sent(monkeypatch, fail_at=1)
    reply = "Dạ " + "máy này lọc tốt bụi mịn và khử mùi, " * 5 + "rất hợp phòng ngủ ạ. Mình muốn em lên đơn luôn không ạ?"
    result = asyncio.run(zalo.send_reply("u1", reply, "Xem sản phẩm: ...", "c1"))
    assert result["status"] == "failed" and len(sent) == 1
