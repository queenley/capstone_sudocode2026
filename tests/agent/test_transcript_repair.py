"""A live call's recognised line, corrected by a model that knows the call (components/voice/repair.py).

No provider: each test hands in a scripted model. What is pinned is the contract around it: the model sees the
products, the summary and the last turns; only a faithful correction replaces the line; and a failure, a slow
answer or a missing model leaves the rules' text, so the caller's words are never lost.
"""
import asyncio

import pytest

from ai_agent_service.components.voice import repair


class Scripted:
    def __init__(self, answer: str = "", *, delay: float = 0.0, error: Exception | None = None):
        self.answer, self.delay, self.error = answer, delay, error
        self.prompts: list[str] = []

    async def ainvoke(self, prompt: str):
        self.prompts.append(prompt)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return type("Reply", (), {"content": self.answer})()


@pytest.mark.asyncio
async def test_a_misheard_product_and_number_come_back_as_said_with_the_call_in_view():
    model = Scripted("cho chị hỏi máy lọc AirPure Y giá bao nhiêu")
    fixed = await repair.repair("cho chị hỏi máy lọc e pia y giá bao nhiêu", summary="Khách hỏi máy lọc phòng ngủ.",
                                recent=[("caller", "chào em"), ("agent", "Dạ em chào chị ạ.")], model=model)
    assert fixed.text == "cho chị hỏi máy lọc AirPure Y giá bao nhiêu" and fixed.outcome == "repaired" and fixed.changed
    prompt = model.prompts[0]
    # The shop's products, the call's summary, its last turns and the heard line all reach the model.
    assert "SKU-" in prompt and "Khách hỏi máy lọc phòng ngủ." in prompt
    assert "Khách: chào em" in prompt and "Bên em: Dạ em chào chị ạ." in prompt
    assert prompt.rstrip().endswith("cho chị hỏi máy lọc e pia y giá bao nhiêu")


@pytest.mark.asyncio
async def test_a_no_heard_as_a_phone_number_is_fixed_but_a_new_sentence_is_refused():
    fixed = await repair.repair("000 em ơi chị chưa mua đâu", model=Scripted("không không không em ơi chị chưa mua đâu"))
    assert fixed.outcome == "repaired" and fixed.text.startswith("không không không")
    # An answer, or another sentence, is not a correction: the rules' text stands.
    strayed = await repair.repair("giá bao nhiêu", model=Scripted("Dạ sản phẩm này giá 5.200.000đ, chị muốn đặt luôn không ạ?"))
    assert strayed.outcome == "rejected" and strayed.text == "giá bao nhiêu"


@pytest.mark.asyncio
@pytest.mark.parametrize("model, outcome", [
    (Scripted(error=RuntimeError("provider down")), "failed"),
    (Scripted("giá bao nhiêu"), "unchanged"),
    (Scripted(""), "rejected"),
])
async def test_the_callers_words_are_never_lost_to_the_model(model, outcome):
    fixed = await repair.repair("giá bao nhiêu", model=model)
    assert fixed.text == "giá bao nhiêu" and fixed.outcome == outcome and not fixed.changed


@pytest.mark.asyncio
async def test_a_slow_model_does_not_hold_the_call(monkeypatch):
    monkeypatch.setattr(repair, "TIMEOUT", 0.05)
    fixed = await repair.repair("giá bao nhiêu", model=Scripted("giá bao nhiêu ạ", delay=1.0))
    assert fixed.outcome == "timeout" and fixed.text == "giá bao nhiêu"


@pytest.mark.asyncio
async def test_without_a_model_the_rules_text_stands(monkeypatch):
    monkeypatch.setattr(repair, "_model", lambda: None)
    fixed = await repair.repair("giá bao nhiêu")
    assert fixed.outcome == "off" and fixed.text == "giá bao nhiêu"


def test_faithful_keeps_corrections_and_refuses_rewrites():
    assert repair.faithful("máy lọc e pia y", "máy lọc AirPure Y")
    assert not repair.faithful("có", "Dạ vâng ạ, chị muốn đặt hàng luôn và giao về Hà Nội trong tuần này")
    assert not repair.faithful("giá bao nhiêu", "")
