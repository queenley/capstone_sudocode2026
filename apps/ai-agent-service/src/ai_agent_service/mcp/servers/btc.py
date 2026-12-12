"""The organisers' reference business logic, shared by every path that serves it.

``docs/design.md`` section 6.1: the catalogue, CRM and order tools wrap
``eval/mock_tools.py`` from the organisers' pack, so a price, a promotion, a
stock level, the COD limit or a moved callback is what the grader computes,
by construction rather than by care. The data is committed under
``data/btc`` and found through
:func:`~src.config.config_manager.btc_data_dir`.

Two paths serve these tools. Our MCP servers serve the API and the
organisers' evaluation command; the harness in ``evaluation/`` answers the
nine organisers' tools with its own copy of the mock, through
``pipeline/eval/bridge.py``. What we add on top of the mock lives here, once,
so both paths answer alike:

- :func:`enrich`: every applied promotion carries its end date, so the
  ``MemoryAgent`` can write ``promo_expiry`` (section 6.1);
- :func:`search_catalog`: a ``catalog.search`` whose words match nothing is
  retried with its typos fixed, then loosely, then against the brands and
  models by their letters, and says which;
- :func:`delivery_estimate`: the mock's own delivery rule, asked before an
  order exists, so the advisor can read the order back with its delivery
  time (PB-09).

**State.** The mock keeps its state in module globals: orders created,
callbacks, tickets, promotions already used once. Three processes load it
(``mcp-catalog``, ``mcp-crm``, ``mcp-order``), and an order created by one
must be visible to ``order.status`` in another, and after a restart. So the
state lives in one Postgres row. A read loads it and never writes it, so
reads take no lock and never queue behind one another. A write runs under a
transaction-scoped advisory lock and stores its result under its
idempotency key: a write tool is never retried (section 6.1), and a key seen
again returns the first outcome instead of creating a second order, which is
how Stripe makes its create and update requests safe to repeat.
:func:`reset` empties the row, which the evaluation runner does per scenario
(section 9.2).

A mock result carrying ``error`` becomes the ``{ok: false}`` envelope, with
the rest of the result as details the model can act on (the expected price
of a ``price_mismatch``, the restock date of an ``out_of_stock``).
"""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import re
import unicodedata
from functools import lru_cache
from types import ModuleType
from typing import Any, Awaitable, Callable

from ...config.config_manager import btc_data_dir
from ...components.guardrails import purchase
from ...components.intake.spelling import QueryFixer
from ..server_base import ToolFailure, database
from . import delivery

logger = logging.getLogger(__name__)

STATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS mock_state (
    id         INT PRIMARY KEY,
    state      JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

#: The advisory lock every process takes around a write. Any fixed number.
_LOCK_KEY = 1510_2026

#: The organisers' tools that change the mock's state (``tools.schema.json``).
WRITES = frozenset({"order.create", "order.update", "order.set_payment", "schedule.callback", "handoff.transfer"})

#: Areas of the mock's delivery rule (``mock_tools._eta``), named as a
#: customer would hear them, each with an address the rule places there.
DELIVERY_AREAS = delivery.DELIVERY_AREAS

_mock: ModuleType | None = None


def mock() -> ModuleType:
    """``eval/mock_tools.py``, imported once from the pack."""
    global _mock
    if _mock is None:
        path = btc_data_dir() / "eval" / "mock_tools.py"
        if not path.exists():
            raise RuntimeError(
                f"The organisers' data is not at {path.parent.parent}. It ships in "
                "apps/ai-agent-service/data/btc; BTC_DATA_DIR points elsewhere."
            )
        spec = importlib.util.spec_from_file_location("btc_mock_tools", path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        _add_synthetic_customers(module)
        _mock = module
    return _mock


def _add_synthetic_customers(module: ModuleType) -> None:
    """The team's synthetic CRM customers (``catalog/crm_seed_synthetic.json``,
    written by ``evaluation/data-generation``), so generated scenarios find their
    callers. Added to the mock's CRM in memory; ``mock_tools.py`` itself stays
    the organisers' file. IDs and phones never collide with the official 50
    (checked here). ``BTC_SYNTHETIC_CRM=0`` turns this off."""
    if os.environ.get("BTC_SYNTHETIC_CRM", "1") == "0":
        return
    path = btc_data_dir() / "catalog" / "crm_seed_synthetic.json"
    if not path.exists():
        return
    known_ids = {c.get("customer_id") for c in module.CRM}
    known_phones = {c.get("phone") for c in module.CRM}
    extra = [
        c for c in json.loads(path.read_text(encoding="utf-8")).get("customers", [])
        if c.get("customer_id") not in known_ids and c.get("phone") not in known_phones
    ]
    module.CRM.extend(extra)
    logger.info("BTC mock: %d synthetic CRM customers added to %d official", len(extra), len(module.CRM) - len(extra))


def reference_date() -> str:
    """The pack's "today", 2026-10-15: the default day of a call."""
    return str(mock().REF)


# ── the shared state ──────────────────────────────────────────────────────


def _dump(m: ModuleType) -> dict[str, Any]:
    return {
        "orders": m._ORDERS,
        "callbacks": m._CALLBACKS,
        "tickets": m._TICKETS,
        "once_used": sorted([list(pair) for pair in m._ONCE_USED]),
    }


def _load(m: ModuleType, state: dict[str, Any]) -> None:
    m._ORDERS.clear()
    m._ORDERS.update(state.get("orders") or {})
    m._CALLBACKS[:] = state.get("callbacks") or []
    m._TICKETS[:] = state.get("tickets") or []
    m._ONCE_USED.clear()
    m._ONCE_USED.update(tuple(pair) for pair in state.get("once_used") or [])


def _serialised(state: dict[str, Any]) -> str:
    return json.dumps(state, sort_keys=True, ensure_ascii=False)


def run_write(
    m: ModuleType, state: dict[str, Any], fn: Callable[..., Any], arguments: dict[str, Any], key: str | None,
    authorization: dict[str, Any] | None = None,
) -> tuple[Any, dict[str, Any] | None]:
    """One write against *state*: the mock's result, and the state to store (None when nothing changed).

    A key already in the state returns the result it got the first time and
    changes nothing. Pure, apart from the mock's globals it loads *state* into.
    """
    remembered = dict(state.get("idempotent") or {})
    consumed = dict(state.get("purchase_consumed") or {})
    if authorization:
        used = consumed.get(authorization["draft_id"])
        if used and (used != key or key not in remembered):
            raise ToolFailure("CONFIRMATION_CONSUMED", "Purchase confirmation was already used", retryable=False)
        if not used and authorization["expires_at"] <= purchase.now():
            raise ToolFailure("CONFIRMATION_EXPIRED", "Purchase confirmation has expired", retryable=False)
        if not key:
            raise ToolFailure("CONFIRMATION_REQUIRED", "Purchase requires an idempotency key", retryable=False)
    if key and key in remembered:
        logger.info("Write replayed under its idempotency key; returning its first result")
        return remembered[key], None
    _load(m, state)
    before = _serialised(_dump(m))
    result = fn(**arguments)
    # A copy, so the mock's globals changing later cannot change what is stored.
    after = json.loads(_serialised(_dump(m)))
    if authorization and isinstance(result, dict) and result.get("order_id") and not result.get("error"):
        consumed[authorization["draft_id"]] = key
    if consumed:
        after["purchase_consumed"] = consumed
    if not key and _serialised(after) == before:
        return result, None
    if key:
        remembered[key] = result
    if remembered:
        after["idempotent"] = remembered
    return result, after


async def _read_state(conn: Any) -> dict[str, Any]:
    cursor = await conn.execute("SELECT state FROM mock_state WHERE id = 1")
    row = await cursor.fetchone()
    return row["state"] if row else {}


async def call(name: str, fn: Callable[..., Any], /, *, idempotency_key: str | None = None,
               call_id: str | None = None, turn_id: str | None = None,
               purchase_authorization: str | None = None, order_group: str | None = None,
               consented_address: str | None = None, **kwargs: Any) -> Any:
    """Run one mock function against the shared state; the envelope's data.

    Arguments left as None are dropped, so the mock's own defaults apply, as
    they would to a caller who did not pass them. A read sees the last
    committed state and writes nothing; a write holds the lock (module
    docstring).

    ``consented_address``: the address as the customer agreed to it, when the
    tool wrote it out more fully for the mock ("Quận 7" -> "Quận 7, TP. Hồ Chí
    Minh"). The consent and its idempotency key were made on those words, so
    they are checked on them; the mock gets the full address.
    """
    m = mock()
    arguments = {k: v for k, v in kwargs.items() if v is not None}
    authorization = None
    if name == "order.create":
        try:
            consent_args = {**arguments, **({'order_group': order_group} if order_group else {}),
                            **({"address": consented_address} if consented_address else {})}
            authorization = purchase.verify(purchase_authorization, consent_args, call_id, turn_id)
            if idempotency_key not in purchase.order_keys(call_id, consent_args):
                raise ValueError("Purchase idempotency key does not match this session and order")
        except ValueError as error:
            raise ToolFailure("CONFIRMATION_REQUIRED", str(error), retryable=False) from error
    pool = await database()
    async with pool.connection() as conn:
        if name not in WRITES:
            # No await between loading the state and reading it: the mock's
            # globals cannot change under this call within the process.
            _load(m, await _read_state(conn))
            return unwrap(name, enrich(name, fn(**arguments)))
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
            result, changed = run_write(m, await _read_state(conn), fn, arguments, idempotency_key, authorization)
            if changed is not None:
                await conn.execute(
                    "INSERT INTO mock_state (id, state) VALUES (1, %s) "
                    "ON CONFLICT (id) DO UPDATE SET state = EXCLUDED.state, updated_at = now()",
                    (_serialised(changed),),
                )
    return unwrap(name, enrich(name, result))


def unwrap(name: str, result: Any) -> Any:
    """The mock's own ``{"error": ...}`` as a business failure the model reads."""
    if isinstance(result, dict) and result.get("error"):
        code = str(result["error"]).upper()
        details = {k: v for k, v in result.items() if k != "error"}
        raise ToolFailure(code, f"{name}: {result['error']}", retryable=False, details=details)
    return result


async def reset() -> None:
    """Forget every order, callback, ticket, used promotion and idempotency key."""
    pool = await database()
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM mock_state")
    logger.info("Mock state reset")


# ── what we add on top of the mock ────────────────────────────────────────


def enrich(name: str, result: Any) -> Any:
    """A mock result with our additions; anything the mock said stays as it said it.

    ``pricing.get_quote`` (and each unit of ``pricing.quote_order``): each applied promotion gets ``end``, its last day
    in ``promotions.json``, the only source of a promotion's expiry, and
    ``name``, what the promotion gives in the shop's words: a gift reported
    as a ``gift_sku`` alone leaves the model to describe it, and it described
    a value the tools never gave.
    """
    if not isinstance(result, dict):
        return result
    known = {promo["promo_code"]: promo for promo in mock().PROMOS}

    def named(promos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{**p, "name": (known.get(p.get("promo_code")) or {}).get("name"),
                 "end": (known.get(p.get("promo_code")) or {}).get("end")} for p in promos]

    if name == "pricing.get_quote" and result.get("applied_promos"):
        return {**result, "applied_promos": named(result["applied_promos"])}
    if name == "pricing.quote_order" and result.get("units"):  # the same for each unit of an order
        return {**result, "units": [{**u, "applied_promos": named(u.get("applied_promos") or [])} for u in result["units"]]}
    return result


def product_of(sku: str) -> tuple[str | None, dict[str, Any] | None]:
    """The product a code belongs to, and the variant when the code is one: ``("SKU-SN-CAS", {...size 39...})``."""
    parent, variant = mock()._parent(sku)
    return (parent["sku"] if parent else None), (dict(variant) if variant else None)


def plain(text: str) -> str:
    """Lower case, no diacritics, hyphens and slashes as spaces: how a customer types."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("-", " ").replace("/", " ")


def words(text: str) -> list[str]:
    """The words of *text* as :func:`plain` writes them, punctuation dropped."""
    return re.findall(r"[a-z0-9]+", plain(text))


def rank(query: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """*items* named with two consecutive words of *query* (its one word, if it has one), most words first, then cheapest.

    A pair, not a word: "máy rửa bát" shares "máy" with every "máy lọc", and
    "nồi cơm điện" shares "nồi" with "nồi chiên", but neither is something
    the shop sells. Whole words, not substrings, so "tủ" is not in "tủa".
    """
    asked = words(query)
    pairs = set(zip(asked, asked[1:]))
    scored, seen = [], set()
    for item in items:
        if item["sku"] in seen:
            continue
        seen.add(item["sku"])
        named = words(" ".join([item["name"], item["category"], item["sku"]]))
        hit = bool(pairs & set(zip(named, named[1:]))) if pairs else bool(asked) and asked[0] in named
        if hit:
            scored.append((len(set(asked) & set(named)), item))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["list_price_vnd"]))
    return [item for _, item in scored]


def categories(prefix: str | None) -> list[str]:
    """The catalogue's category slugs under *prefix*, or all of them."""
    return sorted({p["category"] for p in mock().PRODUCTS if not prefix or p["category"].startswith(prefix)})


#: A brand or model typed this close to the catalogue's, by shared letter triples (Dice), is offered to be confirmed.
FUZZY_DICE = 0.5
#: At most this many products offered on a fuzzy match.
FUZZY_SHOWN = 5


@lru_cache(maxsize=1)
def catalog_fixer() -> QueryFixer:
    """Typos fixed against the catalogue's own words: its names and its categories."""
    texts = [p["name"] for p in mock().PRODUCTS]
    texts += [p["category"].replace("/", " ").replace("-", " ") for p in mock().PRODUCTS]
    return QueryFixer(texts)


@lru_cache(maxsize=1)
def brand_words() -> dict[str, frozenset[str]]:
    """The words that name a brand or a model ("airpure", "xiaomi", "kangaroo"), folded, with the SKUs they name.

    A word of a product's name written with a capital, the first word aside ("Máy", "Quạt"): the part of a name
    a customer can misspell without the kind of product changing. Under four letters ("RO", "UF", "X") they are
    too short to compare by letters.
    """
    named: dict[str, set[str]] = {}
    for product in mock().PRODUCTS:
        for word in re.findall(r"[^\W_]+", product["name"])[1:]:
            if any(c.isupper() for c in word) and len(word) >= 4 and not word.isdigit():
                named.setdefault(plain(word), set()).add(product["sku"])
    return {word: frozenset(skus) for word, skus in named.items()}


def _trigrams(word: str) -> set[str]:
    return {word[i:i + 3] for i in range(len(word) - 2)}


def fuzzy_brands(query: str) -> dict[str, str]:
    """Words of *query* the catalogue does not hold that are close to a brand or model: typed -> brand (folded).

    Close is a shared beginning of four letters or more ("xiaom", "panaso") or most letter triples in common
    ("filips" and "philips", "kangaru" and "kangaroo"). A word close to two brands equally is left out.
    """
    fixer, brands = catalog_fixer(), brand_words()
    found: dict[str, str] = {}
    for typed in words(query):
        if len(typed) < 4 or typed.isdigit() or typed in fixer:
            continue
        scored = []
        for brand in brands:
            if brand.startswith(typed) or typed.startswith(brand):
                scored.append((1.0, brand))
                continue
            mine, theirs = _trigrams(typed), _trigrams(brand)
            dice = 2 * len(mine & theirs) / (len(mine) + len(theirs)) if mine and theirs else 0.0
            if dice >= FUZZY_DICE:
                scored.append((dice, brand))
        scored.sort(reverse=True)
        if scored and (len(scored) == 1 or scored[0][0] > scored[1][0]):
            found[typed] = scored[0][1]
    return found


async def search_catalog(args: dict[str, Any], search: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]) -> dict[str, Any]:
    """``catalog.search``, retried with its typos fixed, then loosely, then by the letters of a brand.

    The mock wants every word of the query in a product's name, so "may loc
    khong khi" typed without diacritics, or "máy lọc không khí cho phòng
    ngủ", finds nothing, and a search that answers "nothing" to the name of a
    category the shop sells makes the model say the shop does not sell it.

    1. As asked: ``match`` exact.
    2. With typos fixed and diacritics put back from the catalogue's own words
       (``intake.spelling``: "panasonc" -> "panasonic", "locj" -> "lọc"):
       exact again, with ``spelling`` saying what was read as what.
    3. Loosely: one category at a time, because the mock answers at most 20
       products and the catalogue has more; ranked by a phrase in common.
    4. A brand or model typed close to one the shop sells ("xiaom",
       "filips"): ``match`` fuzzy, the products of that brand, for the advisor
       to confirm with the customer before offering any.

    *search* runs one mock search, through whichever path serves the tools,
    and returns its data.
    """
    found = await search(args)
    if found.get("items") or not args.get("query"):
        return {**found, "match": "exact"}
    fixed = catalog_fixer().fix(args["query"])
    spelling = {"spelling": dict(fixed.spelling)} if fixed.spelling else {}
    if fixed.changed:
        found = await search({**args, "query": fixed.text})
        if found.get("items"):
            return {**found, "match": "exact", **spelling}
    rest = {k: v for k, v in args.items() if k != "query"}
    loose: list[dict[str, Any]] = []
    for category in categories(args.get("category")):
        loose += (await search({**rest, "category": category})).get("items") or []
    ranked = rank(fixed.text, loose)
    if ranked:
        return {"items": ranked[:10], "total": len(ranked), "match": "loose", **spelling}
    close = fuzzy_brands(fixed.text)
    named = set().union(*(brand_words()[brand] for brand in close.values())) if close else set()
    offered = list({item["sku"]: item for item in loose if item["sku"] in named}.values())
    if offered:
        offered.sort(key=lambda item: item["list_price_vnd"])
        return {"items": offered[:FUZZY_SHOWN], "total": len(offered), "match": "fuzzy",
                "spelling": {**fixed.spelling, **close}}
    return {"items": [], "total": 0, "match": "none", **spelling}


def _working_days(start: str, end: str) -> int:
    """Days after *start*, up to and including *end*, that the mock delivers on."""
    return delivery.working_days(mock(), start, end)


def delivery_estimate(address: str | None, on: str) -> dict[str, Any]:
    """When an order placed on *on* would arrive, by the mock's own rule (``mock_tools._eta``).

    With an address: its working days and date, which ``order.create`` will
    then return as ``estimated_delivery``. Without one the area decides, so
    both areas are given and no single figure is: a number for an address
    nobody gave would be a promise nobody made.
    """
    return delivery.estimate(mock(), address, on)
