"""Typos, Telex left-overs and missing diacritics are fixed in what is searched for, never guessed.

``components/intake/spelling.py``, used by ``kb_search`` and ``catalog_search``; and the product a follow-up
question points back at, added to the knowledge search (``pipeline/hot/nodes.py``, ``with_product``).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ai_agent_service.components.intake.spelling import QueryFixer, telex
from ai_agent_service.components.knowledge.corpus import policy_chunks
from ai_agent_service.components.knowledge.search import KnowledgeBase
from ai_agent_service.mcp.servers import btc
from ai_agent_service.pipeline.hot.nodes import with_product

POLICY = Path(__file__).resolve().parents[2] / "apps" / "ai-agent-service" / "data" / "btc" / "policy"

FIXER = QueryFixer([
    "Chính sách đổi trả trong 7 ngày. Bảo hành máy lọc không khí 24 tháng.",
    "Máy lọc nước thay lõi định kỳ. Phí giao hàng theo vùng.",
    "Quạt đứng Panasonic. Còn hàng. Con của khách.",
    "bàn ghế, bán hàng",
])


# ── one word ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("typed, meant", [("locj", "loc"), ("khoong", "khong"), ("dduowcj", "duoc"), ("nuowcs", "nuoc")])
def test_telex_keys_are_taken_out(typed, meant):
    assert telex(typed) == meant


@pytest.mark.parametrize("typed, meant", [
    ("locj", "loc"),            # Telex left-over
    ("bao", None),              # a word already
    ("hanhh", "hanh"),          # one letter too many
    ("panasonc", "panasonic"),  # one letter missing
    ("chinhs", "chinh"),        # a tone key typed after the word
])
def test_a_word_becomes_the_one_vocabulary_word_closest_to_it(typed, meant):
    assert FIXER.correct(typed) == meant


def test_a_short_word_is_never_guessed():
    assert FIXER.correct("xyz") is None


def test_two_words_equally_close_are_a_guess_and_the_word_stays():
    fixer = QueryFixer(["ban hang", "bat hang"])
    assert fixer.correct("baxh") is None  # one edit from neither, and "bah?" would be two
    tie = QueryFixer(["mang loc", "mong loc"])
    assert tie.correct("ming") is None  # "mang" and "mong" both one edit away


def test_an_edit_past_the_limit_is_not_taken():
    fixer = QueryFixer(["Kangaroo"])
    assert fixer.correct("kangaru") is None  # two edits on a seven-letter word: one is the limit


# ── the query ─────────────────────────────────────────────────────────────


def test_a_query_without_diacritics_gets_them_back_from_its_neighbours():
    fixed = FIXER.fix("chinh sach doi tra")
    assert fixed.text == "chính sách đổi trả" and fixed.restored


def test_a_query_with_diacritics_only_fills_a_word_the_vocabulary_never_writes_bare():
    fixed = FIXER.fix("chính sach của con")
    assert fixed.text == "chính sách của con"  # "con" is a word as typed: left alone


def test_codes_amounts_and_tokens_are_left_alone():
    fixed = FIXER.fix("giao <ADDR_1> 249k AX40")
    assert "<ADDR_1>" in fixed.text and "249k" in fixed.text and "AX40" in fixed.text
    assert fixed.spelling == {}


def test_what_the_customer_typed_is_reported_with_what_was_searched():
    fixed = FIXER.fix("bao hanhh may loc")
    assert fixed.spelling == {"hanhh": "hành"}
    assert fixed.text.startswith("bảo hành máy lọc")


# ── kb_search ─────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    return KnowledgeBase(policy_chunks(POLICY))


def test_the_knowledge_search_finds_the_same_passage_typed_without_diacritics_or_with_a_typo(kb):
    asked = kb.search("Chính sách đổi trả hàng trong bao lâu?")
    bare = kb.search("chinh sach doi tra hang trong bao lau?")
    typo = kb.search("chinh sachs doi traa hang trong bao lau?")
    top = asked.hits[0].chunk.chunk_id
    assert bare.hits[0].chunk.chunk_id == top and typo.hits[0].chunk.chunk_id == top
    assert bare.query == "chinh sach doi tra hang trong bao lau?"  # what was asked stays as asked
    assert bare.searched and "đổi trả" in bare.searched
    assert typo.spelling and asked.searched is None


# ── catalog_search ────────────────────────────────────────────────────────


async def _search(query):
    async def mock_search(args):
        return btc.mock().catalog_search(**{k: v for k, v in args.items() if v is not None})
    return await btc.search_catalog({"query": query, "category": None, "sku": None, "max_price_vnd": None,
                                     "min_room_area_m2": None}, mock_search)


@pytest.mark.asyncio
@pytest.mark.parametrize("query, sku", [("quat Panasonc", "SKU-FAN-DC1"), ("pigon", "SKU-MB-BOT"),
                                        ("medella", "SKU-MB-PUMP2"), ("locj nuowcs", "SKU-WF-RO9")])
async def test_a_typo_in_a_product_s_name_still_finds_it_and_says_what_was_read(query, sku):
    found = await _search(query)
    assert found["match"] in ("exact", "loose")
    assert sku in {item["sku"] for item in found["items"]}
    assert found["spelling"]


@pytest.mark.asyncio
@pytest.mark.parametrize("query, sku", [("filips", "SKU-AF-6L"), ("kangaru", "SKU-WF-RO10")])
async def test_a_brand_spelt_close_is_offered_as_fuzzy_to_be_confirmed(query, sku):
    found = await _search(query)
    assert found["match"] == "fuzzy"
    assert [item["sku"] for item in found["items"]] == [sku]


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["tủ lạnh", "nồi cơm điện", "Sony", "máy sấy tóc", "máy rửa bát"])
async def test_what_the_shop_does_not_sell_is_not_spelt_into_something_it_does(query):
    found = await _search(query)
    assert found["match"] == "none" and found["items"] == []


# ── a follow-up question ──────────────────────────────────────────────────

SEEN = [{"sku": "SKU-AP-X", "name": "Máy lọc không khí AirPure X"},
        {"sku": "SKU-MB-STR1", "name": "Xe đẩy gấp gọn Joie Pact"}]


@pytest.mark.parametrize("said", ["cái đó bảo hành mấy năm", "máy này đổi trả được không", "nó có giảm giá không"])
def test_a_question_pointing_back_is_searched_with_the_last_product(said):
    assert with_product(said, SEEN) == f"{said} (Xe đẩy gấp gọn Joie Pact)"


@pytest.mark.parametrize("said", ["AirPure X bảo hành sao", "phí giao hàng bao nhiêu", "có nồi chiên không"])
def test_a_question_that_names_its_product_or_points_at_none_is_searched_as_said(said):
    assert with_product(said, SEEN) == said


def test_no_product_seen_no_change():
    assert with_product("cái đó bảo hành mấy năm", []) == "cái đó bảo hành mấy năm"
