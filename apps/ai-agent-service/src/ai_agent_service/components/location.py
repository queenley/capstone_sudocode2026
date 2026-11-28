"""Where a place is, and which delivery zone of the shop's policy (VC-01) it falls in, with the reason.

A customer says "giao ở Thủ Đức". The organisers' delivery rule (``mock_tools._eta``) only looks for "hà nội", "hcm",
"hồ chí minh" or "đà nẵng" in the address, so Thủ Đức, a part of Ho Chi Minh City, was dated as "another province"
(4 days) and the assistant could not say which city it is in. This module resolves the place first:

1. **The gazetteer** below: the districts of the three cities (inner and outer), the provinces VC-01 names (the
   near ones; the Central Highlands and the North-West) and the islands. Offline, free and the same every run, so an
   evaluation never depends on the network.
2. **Google Maps** (the Geocoding API) for a place the gazetteer does not know (a small ward, a misspelling, a
   landmark) or one abroad, when ``GOOGLE_MAPS_API_KEY`` is set and the database is not an evaluation one. A place
   in Vietnam: its province and district are matched to the same zones. A place in another country is **refused**:
   the shop delivers in Vietnam only, so no time is given and ``order_create`` refuses the address.

The zones and their working days are VC-01's (``data/btc/policy/chinh-sach-van-chuyen-thanh-toan.md``). Names are the
ones the policy uses (before the 2025 merger of provinces): a place Google reports under a merged province is
matched by its own district or town name first.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from typing import Any

from .intake.text import plain

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
TIMEOUT_SECONDS = 2.5


@dataclass(frozen=True)
class Zone:
    code: str
    label: str
    days: str
    note: str = ""


#: VC-01's rows.
INNER = Zone("noi_thanh", "nội thành Hà Nội, TP.HCM, Đà Nẵng", "1–2", "đặt sau 16h tính từ ngày kế tiếp")
NEAR = Zone("ngoai_thanh_lan_can", "ngoại thành 3 thành phố lớn; Bình Dương, Đồng Nai, Hải Phòng, Cần Thơ", "2–3")
OTHER = Zone("tinh_khac", "tỉnh thành khác", "2–4")
HIGHLANDS = Zone("tay_nguyen_tay_bac", "Tây Nguyên, Tây Bắc", "3–5")
REMOTE = Zone("vung_sau_hai_dao", "vùng sâu, hải đảo", "5–7", "không nhận hàng cồng kềnh")

CITIES = {"hcm": "TP. Hồ Chí Minh", "hn": "Hà Nội", "dn": "Đà Nẵng"}

#: (names as Vietnamese write them, city, zone). The first matching row wins, so islands and outer districts come
#: before the cities. Matching drops accents and case (``plain``); the name as written is what the customer is told.
_ROWS: list[tuple[tuple[str, ...], str | None, Zone]] = [
    (("Phú Quốc", "Côn Đảo", "Lý Sơn", "Cô Tô", "Bạch Long Vĩ", "Phú Quý", "Cồn Cỏ", "Nam Du", "Cù Lao Chàm",
      "Trường Sa", "Hoàng Sa"), None, REMOTE),
    (("Củ Chi", "Hóc Môn", "Bình Chánh", "Nhà Bè", "Cần Giờ"), "hcm", NEAR),
    (("Sơn Tây", "Ba Vì", "Chương Mỹ", "Đan Phượng", "Đông Anh", "Gia Lâm", "Hoài Đức", "Mê Linh", "Mỹ Đức",
      "Phú Xuyên", "Phúc Thọ", "Quốc Oai", "Sóc Sơn", "Thạch Thất", "Thanh Oai", "Thanh Trì", "Thường Tín",
      "Ứng Hòa"), "hn", NEAR),
    (("Hòa Vang",), "dn", NEAR),
    (("Thủ Đức", "Quận 1", "Quận 2", "Quận 3", "Quận 4", "Quận 5", "Quận 6", "Quận 7", "Quận 8", "Quận 9",
      "Quận 10", "Quận 11", "Quận 12", "Bình Thạnh", "Gò Vấp", "Phú Nhuận", "Tân Bình", "Tân Phú", "Bình Tân",
      "Q1", "Q3", "Q7", "Q10", "Sài Gòn", "Saigon", "Hồ Chí Minh", "HCM", "TPHCM"), "hcm", INNER),
    (("Ba Đình", "Hoàn Kiếm", "Hai Bà Trưng", "Đống Đa", "Tây Hồ", "Cầu Giấy", "Thanh Xuân", "Hoàng Mai",
      "Long Biên", "Bắc Từ Liêm", "Nam Từ Liêm", "Hà Đông", "Hà Nội", "Hanoi"), "hn", INNER),
    (("Hải Châu", "Thanh Khê", "Sơn Trà", "Ngũ Hành Sơn", "Liên Chiểu", "Cẩm Lệ", "Đà Nẵng", "Danang"), "dn", INNER),
    (("Bình Dương", "Thủ Dầu Một", "Dĩ An", "Thuận An", "Bến Cát", "Tân Uyên", "Đồng Nai", "Biên Hòa", "Long Thành",
      "Nhơn Trạch", "Hải Phòng", "Cần Thơ", "Ninh Kiều"), None, NEAR),
    (("Kon Tum", "Gia Lai", "Pleiku", "Đắk Lắk", "Đắc Lắc", "Buôn Ma Thuột", "Đắk Nông", "Gia Nghĩa", "Lâm Đồng",
      "Đà Lạt", "Bảo Lộc", "Lào Cai", "Sa Pa", "Sapa", "Yên Bái", "Điện Biên", "Hòa Bình", "Lai Châu", "Sơn La",
      "Mộc Châu"), None, HIGHLANDS),
    # Provinces that mean "another province" (VC-01's third row), so a known province is never a guess.
    (("An Giang", "Bà Rịa", "Vũng Tàu", "Bắc Giang", "Bắc Kạn", "Bạc Liêu", "Bắc Ninh", "Bến Tre", "Bình Định",
      "Bình Phước", "Bình Thuận", "Cà Mau", "Cao Bằng", "Đồng Tháp", "Hà Giang", "Hà Nam", "Hà Tĩnh", "Hải Dương",
      "Hậu Giang", "Hưng Yên", "Khánh Hòa", "Nha Trang", "Kiên Giang", "Rạch Giá", "Lạng Sơn", "Long An",
      "Nam Định", "Nghệ An", "Vinh", "Ninh Bình", "Ninh Thuận", "Phú Thọ", "Phú Yên", "Quảng Bình", "Quảng Nam",
      "Hội An", "Quảng Ngãi", "Quảng Ninh", "Hạ Long", "Quảng Trị", "Sóc Trăng", "Tây Ninh", "Thái Bình",
      "Thái Nguyên", "Thanh Hóa", "Thừa Thiên Huế", "Huế", "Tiền Giang", "Mỹ Tho", "Trà Vinh", "Tuyên Quang",
      "Vĩnh Long", "Vĩnh Phúc", "Cao Lãnh"), None, OTHER),
]
_PLACES = [(tuple((plain(name), name) for name in names), city, zone) for names, city, zone in _ROWS]


def _contains(text: str, name: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", text) is not None


def _match(text: str) -> tuple[str, str | None, Zone] | None:
    """The first gazetteer row naming a place in *text* (plain, accents dropped): (the name as written, city, zone)."""
    for names, city, zone in _PLACES:
        for key, name in names:
            if _contains(text, key):
                return name, city, zone
    return None


def _google_enabled() -> bool:
    if not os.environ.get("GOOGLE_MAPS_API_KEY", "").strip():
        return False
    name = os.environ.get("DATABASE_URL", "").rsplit("/", 1)[-1].split("?", 1)[0]
    return not name.endswith("_eval")


def _geocode(place: str) -> dict[str, Any] | None:
    """Google's best match for *place* in Vietnam: its address and administrative names, or None."""
    import httpx

    try:
        # No country filter: a place abroad is found as such, not forced onto a Vietnamese one of the same name.
        response = httpx.get(GEOCODE_URL, timeout=TIMEOUT_SECONDS, params={
            "address": place, "region": "vn", "language": "vi", "key": os.environ["GOOGLE_MAPS_API_KEY"].strip()})
        body = response.json()
    except Exception as error:  # noqa: BLE001 - no map is a place left unresolved, never a failed tool
        logger.warning("Google geocoding failed: %s", type(error).__name__)
        return None
    if body.get("status") != "OK" or not body.get("results"):
        if body.get("status") not in ("OK", "ZERO_RESULTS"):
            logger.warning("Google geocoding answered %s", body.get("status"))
        return None
    best = body["results"][0]
    parts = best.get("address_components") or []
    names = {kind: part.get("long_name") for part in parts
             for kind in part.get("types") or [] if kind.startswith(("administrative_area", "locality", "sublocality"))}
    country = next((part for part in parts if "country" in (part.get("types") or [])), {})
    return {"formatted_address": best.get("formatted_address"),
            "country": country.get("long_name"), "country_code": country.get("short_name"),
            "province": names.get("administrative_area_level_1"),
            "district": names.get("administrative_area_level_2") or names.get("locality")
            or names.get("sublocality_level_1")}


def reason(place: str, city: str | None, zone: Zone) -> str:
    """Why delivery takes what it takes, in the words a customer is told."""
    where = f"{place} thuộc {CITIES[city]}" if city else place
    if zone is INNER:
        why = f"{where}, khu vực nội thành"
    elif zone is NEAR and city:
        why = f"{where}, khu vực ngoại thành"
    else:
        why = f"{where} thuộc nhóm {zone.label}"
    note = f"; {zone.note}" if zone.note else ""
    return (f"{why} nên theo chính sách vận chuyển (VC-01) giao trong {zone.days} ngày làm việc, không tính Chủ nhật "
            f"và ngày nghỉ lễ{note}.")


def lookup(place: str | None) -> dict[str, Any]:
    """Resolve *place* (an address or a bare district, ward or town) to its city or province and VC-01 zone."""
    text = (place or "").strip()
    if not text:
        return {"found": False, "reason": "Chưa có địa chỉ: hỏi khách quận, huyện và tỉnh hoặc thành phố nhận hàng."}
    hit = _match(plain(text))
    source = "gazetteer"
    google = None
    if hit is None and _google_enabled():
        google = _geocode(text)
        if google and google.get("country_code") and google["country_code"] != "VN":
            country = google.get("country") or google["country_code"]
            return {"found": True, "in_vietnam": False, "query": text, "source": "google_maps", "country": country,
                    "formatted_address": google.get("formatted_address"), "zone": None,
                    "delivery_days_range": None, "policy": "VC-01",
                    "deliverable": False,
                    # Refused: the shop delivers in Vietnam only (VC-01 lists Vietnamese provinces and nothing else).
                    "reason": (f"{text} ở {country}. Shop chỉ giao hàng trong Việt Nam (chính sách vận chuyển VC-01 "
                               "chỉ có các tỉnh thành Việt Nam) nên không nhận giao tới địa chỉ này. Anh/chị có "
                               "thể nhận hàng tại một địa chỉ ở Việt Nam.")}
        if google:
            hit = _match(plain(" ".join(str(v) for v in (google["district"], google["province"],
                                                         google["formatted_address"]) if v)))
            if hit is None and google.get("province"):
                # In Vietnam, in a province the gazetteer does not name (a new name after the 2025 merger): VC-01's
                # "another province" row, said with the province Google gives.
                hit = (google["province"], None, OTHER)
            source = "google_maps"
    if hit is None:
        return {"found": False, "query": text, "source": "google_maps" if google else source,
                "reason": "Chưa xác định được nơi này thuộc tỉnh hoặc thành phố nào: hỏi khách tỉnh hoặc thành phố."}
    name, city, zone = hit
    shown = name
    province = CITIES.get(city) if city else (google or {}).get("province")
    return {
        "found": True, "in_vietnam": True, "deliverable": True, "query": text, "source": source,
        "city": CITIES.get(city), "province": province,
        "formatted_address": (google or {}).get("formatted_address"),
        "zone": zone.code, "zone_label": zone.label, "delivery_days_range": zone.days,
        "bulky_goods_ok": zone is not REMOTE,
        "policy": "VC-01", "reason": reason(shown, city, zone),
        # The address with its city named, so the organisers' rule (which reads the city's name) dates it right.
        "normalized_address": with_city(text, city),
    }


def with_city(address: str, city: str | None) -> str:
    """*address* with its city's name added when it is one of the three and the address does not say so."""
    if not city or not address:
        return address
    text = plain(address)
    named = {"hcm": ("ho chi minh", "hcm", "tphcm", "sai gon"), "hn": ("ha noi",), "dn": ("da nang",)}[city]
    if any(_contains(text, name) for name in named):
        return address
    return f"{address.rstrip(' ,.')}, {CITIES[city]}"


def normalized(address: str | None) -> str | None:
    """The address as the delivery rule should read it (the city added); unchanged when it is not resolved."""
    if not address:
        return address
    hit = _match(plain(address))
    return with_city(address, hit[1]) if hit else address
