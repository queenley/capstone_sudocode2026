"""Delivery places (components/location.py): the zone of VC-01 and its reason, Google for the rest, abroad refused."""

import asyncio

import pytest

from ai_agent_service.components import location


@pytest.mark.parametrize("place, zone, days, city", [
    ("giao ở Thủ Đức", "noi_thanh", "1–2", "TP. Hồ Chí Minh"),
    ("12 Võ Văn Ngân, thu duc", "noi_thanh", "1–2", "TP. Hồ Chí Minh"),
    ("quan 10", "noi_thanh", "1–2", "TP. Hồ Chí Minh"),
    ("Củ Chi", "ngoai_thanh_lan_can", "2–3", "TP. Hồ Chí Minh"),
    ("Long Biên", "noi_thanh", "1–2", "Hà Nội"),
    ("Đông Anh", "ngoai_thanh_lan_can", "2–3", "Hà Nội"),
    ("Dĩ An, Bình Dương", "ngoai_thanh_lan_can", "2–3", None),
    ("Đà Lạt", "tay_nguyen_tay_bac", "3–5", None),
    ("Phú Quốc", "vung_sau_hai_dao", "5–7", None),
    ("Nha Trang", "tinh_khac", "2–4", None),
])
def test_the_gazetteer_knows_the_policys_zones_offline(monkeypatch, place, zone, days, city):
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    found = location.lookup(place)
    assert found["found"] and found["deliverable"] and found["source"] == "gazetteer"
    assert (found["zone"], found["delivery_days_range"], found["city"]) == (zone, days, city)
    assert "VC-01" in found["reason"] and days in found["reason"]


def test_thu_duc_is_said_to_be_in_ho_chi_minh_city_with_the_reason():
    found = location.lookup("Thủ Đức")
    assert found["reason"].startswith("Thủ Đức thuộc TP. Hồ Chí Minh, khu vực nội thành")
    assert found["normalized_address"] == "Thủ Đức, TP. Hồ Chí Minh"
    assert location.normalized("5 Lê Lợi, Quận 1, TP.HCM") == "5 Lê Lợi, Quận 1, TP.HCM"  # already named
    assert location.lookup("Phú Quốc")["bulky_goods_ok"] is False


def _google(monkeypatch, results):
    calls = []

    class Response:
        def json(self):
            return {"status": "OK" if results else "ZERO_RESULTS", "results": results}

    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db:5432/app_db")
    monkeypatch.setattr("httpx.get", lambda url, **kw: calls.append(kw["params"]) or Response())
    return calls


def _result(address, *parts):
    return [{"formatted_address": address,
             "address_components": [{"long_name": name, "short_name": short, "types": [kind]}
                                    for name, short, kind in parts]}]


def test_an_unknown_place_in_vietnam_is_resolved_by_google(monkeypatch):
    calls = _google(monkeypatch, _result("Xã Tân Hiệp, Hóc Môn, Hồ Chí Minh, Việt Nam",
                                          ("Hóc Môn", "Hóc Môn", "administrative_area_level_2"),
                                          ("Hồ Chí Minh", "Hồ Chí Minh", "administrative_area_level_1"),
                                          ("Việt Nam", "VN", "country")))
    found = location.lookup("xã Tân Hiệp")
    assert calls and found["source"] == "google_maps" and found["zone"] == "ngoai_thanh_lan_can"


def test_a_new_province_name_from_google_is_another_province(monkeypatch):
    _google(monkeypatch, _result("Phường X, Tỉnh Mới, Việt Nam",
                                 ("Tỉnh Mới", "Tỉnh Mới", "administrative_area_level_1"), ("Việt Nam", "VN", "country")))
    found = location.lookup("phường X")
    assert found["zone"] == "tinh_khac" and "Tỉnh Mới" in found["reason"]


def test_a_place_abroad_is_refused(monkeypatch):
    _google(monkeypatch, _result("Paris, Pháp", ("Paris", "Paris", "locality"), ("Pháp", "FR", "country")))
    found = location.lookup("Paris")
    assert found["found"] and found["in_vietnam"] is False and found["deliverable"] is False
    assert found["delivery_days_range"] is None and "chỉ giao hàng trong Việt Nam" in found["reason"]


def test_google_is_never_called_on_an_evaluation_database(monkeypatch):
    calls = _google(monkeypatch, [])
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db:5432/app_db_eval")
    assert location.lookup("abcxyz")["found"] is False and calls == []


def test_delivery_estimate_dates_thu_duc_as_ho_chi_minh_city(monkeypatch):
    from ai_agent_service.mcp.servers import catalog

    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    bare = catalog.btc.delivery_estimate("Thủ Đức", "2026-10-15")
    dated = asyncio.run(catalog.delivery_estimate(address="Thủ Đức", on="2026-10-15"))
    assert dated["delivery_days"] == 2 < bare["delivery_days"]  # the organisers' rule alone took it for a province
    assert dated["policy_days_range"] == "1–2" and dated["city_or_province"] == "TP. Hồ Chí Minh"
    assert dated["normalized_address"] == "Thủ Đức, TP. Hồ Chí Minh" and "nội thành" in dated["reason"]


@pytest.mark.parametrize("address", ["Quận 7", "12 Võ Văn Ngân, Thủ Đức"])
def test_an_order_to_a_place_written_out_in_full_keeps_its_consent(monkeypatch, address):
    """order_create writes "Quận 7" out as "Quận 7, TP. Hồ Chí Minh" for the mock; the customer's consent and its
    idempotency key were made on "Quận 7". They must still match, or every such order is refused as unconfirmed."""
    from dataclasses import replace

    from ai_agent_service.agents.advisor import AgentContext
    from ai_agent_service.components.guardrails import purchase
    from ai_agent_service.mcp.servers import btc, crm

    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    monkeypatch.setattr(purchase, "derived_key", lambda _: b"synthetic-test-key")

    class Reached(Exception):
        """The consent was accepted: the call went on to the mock's database."""

    async def database():
        raise Reached
    monkeypatch.setattr(btc, "database", database)

    args = {"sku": "SKU-SYNTHETIC-A", "price_vnd": 123000, "qty": 1, "customer_phone": "0900000000",
            "on": "2026-10-15", "address": address}
    context = AgentContext(call_id="synthetic-call", turn_id="prepare", channel="web")
    pending = purchase.draft(args, context)
    confirmed = purchase.answer(pending, call_id=context.call_id, channel="web", turn_id="confirm",
                                said="vâng", last_reply=pending["question"])
    context = replace(context, turn_id="confirm", pending_purchase=confirmed,
                      last_agent_said=pending["question"], customer_said="vâng")
    token = purchase.receipt(confirmed, args, context)
    key = purchase.order_key(context.call_id, purchase.payload(args))
    with pytest.raises(Reached):
        asyncio.run(crm.order_create(**args, call_id=context.call_id, turn_id=context.turn_id,
                                     purchase_authorization=token, idempotency_key=key))


def test_location_lookup_reads_the_address_behind_its_vault_token():
    """The model sees <ADDR_1>; the gazetteer must get the words (2026-12-05: a lookup of "Cầu Giấy, Hà Nội" found
    nowhere and no order was placed)."""
    from types import SimpleNamespace

    from ai_agent_service.components.intake.pii import Vault
    from ai_agent_service.mcp.tools import ToolGuardMiddleware

    class Request(SimpleNamespace):
        def override(self, **changes):
            return Request(**{**self.__dict__, **changes})

    vault = Vault()
    token = vault.put("ADDR", "Cầu Giấy, Hà Nội")
    context = SimpleNamespace(account_id=None, on=None, customer_phone=None, tier="UNKNOWN", lane="NEW",
                              addresses={}, vault=vault, customer_id=None, call_id=None)
    request = Request(runtime=SimpleNamespace(context=context), tool=SimpleNamespace(name="location_lookup",
                                                                                     args={"place": {}}),
                      tool_call={"name": "location_lookup", "args": {"place": token}, "id": "1"})
    place = ToolGuardMiddleware.__new__(ToolGuardMiddleware)._with_context(request).tool_call["args"]["place"]
    assert place == "Cầu Giấy, Hà Nội"
    assert location.lookup(place)["found"]
