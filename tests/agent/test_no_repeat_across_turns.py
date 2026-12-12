"""A line the customer heard in an earlier turn is not said again unless they ask for it."""

from langchain_core.messages import AIMessage, HumanMessage

from ai_agent_service.pipeline.hot.nodes import heard_before, repeats_earlier_turn

EARLIER = ("Dạ em đã tạo đơn OD600001 ạ. Nhân viên sẽ gọi xác nhận trước khi giao chị nhé. "
           "Chị cho em xin số điện thoại nhé")


def _state(customer: str) -> dict:
    return {"messages": [HumanMessage("đặt giúp chị"), AIMessage(EARLIER), HumanMessage(customer)]}


def test_earlier_turns_are_split_into_sentences():
    assert heard_before(_state("bao giờ giao em")) == (
        "Dạ em đã tạo đơn OD600001 ạ.", "Nhân viên sẽ gọi xác nhận trước khi giao chị nhé.",
        "Chị cho em xin số điện thoại nhé")


def test_the_same_line_with_other_courtesy_words_is_a_repeat():
    heard = heard_before(_state("bao giờ giao em"))
    assert repeats_earlier_turn("Nhân viên sẽ gọi xác nhận trước khi giao ạ.", heard)
    assert repeats_earlier_turn("Dạ nhân viên sẽ gọi xác nhận trước khi giao.", heard)


def test_new_information_questions_and_requests_are_said():
    heard = heard_before(_state("bao giờ giao em"))
    assert not repeats_earlier_turn("Dự kiến giao ngày 15/12 ạ.", heard)
    assert not repeats_earlier_turn("Nhân viên sẽ gọi xác nhận trước khi giao chị nhé?", heard)
    # A request the customer has not answered yet is asked again on purpose.
    assert not repeats_earlier_turn("Chị cho em xin số điện thoại nhé.", heard)
    # So is an order read back or its code.
    assert not repeats_earlier_turn("Dạ em đã tạo đơn OD600001 ạ, mã đơn OD600001.", heard)


def test_asking_to_hear_it_again_lets_everything_be_said():
    for asked in ("em nhắc lại giúp chị với", "chị chưa nghe rõ", "doc lai giup chi"):
        assert heard_before(_state(asked)) == ()


def test_first_turn_has_nothing_heard():
    assert heard_before({"messages": [HumanMessage("alo")]}) == ()


def test_a_turn_that_asks_nothing_is_told_apart_from_a_question():
    from ai_agent_service.pipeline.hot.nodes import customer_asks
    assert not customer_asks(_state("Làm ơn cập nhật giúp anh nhé."))
    assert not customer_asks(_state("Đúng rồi em, lên đơn giúp chị nhé."))
    assert customer_asks(_state("Mã theo dõi vẫn là VN0032TRK phải không em?"))
    assert customer_asks(_state("gia bao nhieu em"))
    assert customer_asks(_state(""))  # silence: "em vẫn đang nghe" is said as it is


def test_a_line_told_in_other_words_is_rewritten_only_at_the_looser_share():
    from ai_agent_service.pipeline.hot.nodes import REWRITE_SHARE
    heard = ("Dạ, em đã gửi yêu cầu đổi địa chỉ đơn OD900302 sang Thủ Đức, TP.HCM rồi ạ.",)
    again = "Dạ, em đã cập nhật địa chỉ giao đơn OD900302 sang Thủ Đức, TP.HCM rồi ạ."
    assert not repeats_earlier_turn(again, heard)
    assert repeats_earlier_turn(again, heard, REWRITE_SHARE)
