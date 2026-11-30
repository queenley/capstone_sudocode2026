"""A live call's recognised line, corrected by a small model that knows the call.

The rules (``recognition.process``: echo, backchannel, the product-name lexicon)
run first and take no model. This step runs after them on every accepted voice
turn: one call to ``agents.transcript`` in ``config/models.yaml`` with the
shop's products, the call's working summary and its last turns, so a
misheard product name or number ("không không không" read as "000") comes
back as the caller said it.

The model may only correct: :func:`faithful` refuses an answer that strays
from what was heard (other words, much longer or shorter), and then the
rules' text stands. So does a missing model, a provider error or a reply
slower than :data:`TIMEOUT`. A call never waits on this step for longer than
that, and never loses the caller's words to it.

Live calls only: benchmarks and evaluations keep ``recognition.process``,
which takes no model.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable

from ...config.config_manager import btc_data_dir, get_models_config, load_prompt

logger = logging.getLogger(__name__)

#: Seconds the call waits for the model before it goes on with the rules' text.
TIMEOUT = 4.0
#: How much of the heard line, word for word, a correction must keep.
MIN_SIMILARITY = 0.6
#: Turns of the call the model sees, besides the summary.
RECENT_TURNS = 6


@dataclass(frozen=True)
class Repair:
    text: str
    #: "repaired", "unchanged", "rejected" (strayed from what was heard), "failed", "timeout" or "off".
    outcome: str
    ms: int

    @property
    def changed(self) -> bool:
        return self.outcome == "repaired"


def faithful(heard: str, candidate: str) -> bool:
    """Whether *candidate* is a correction of *heard*, not another sentence."""
    before, after = heard.casefold().split(), candidate.casefold().split()
    if not after:
        return False
    if not before:
        return False
    if not (0.5 * len(before) - 2 <= len(after) <= 1.6 * len(before) + 2):
        return False
    return difflib.SequenceMatcher(None, before, after).ratio() >= MIN_SIMILARITY


def _clean(reply: Any) -> str:
    text = str(getattr(reply, "content", reply) or "").strip()
    first = text.splitlines()[0].strip() if text else ""
    return first.strip('"“”\'').strip()


@lru_cache(maxsize=1)
def products() -> str:
    """The organisers' catalogue as the model reads it: one product a line, its sku, name and brand."""
    path = btc_data_dir() / "catalog" / "products.json"
    if not path.exists():
        return "(không có)"
    rows = json.loads(path.read_text(encoding="utf-8")).get("products", [])
    return "\n".join(f"- {p.get('sku')}: {p.get('name')} ({p.get('brand')})" for p in rows if p.get("name")) or "(không có)"


@lru_cache(maxsize=1)
def _model() -> Any:
    """``agents.transcript``'s model, or None (the file names none, the switch is off, or no key)."""
    if not get_models_config().voice.asr_repair:
        return None
    from ...agents.base import model_for

    return model_for("transcript")


def _turns(recent: Iterable[tuple[str, str]]) -> str:
    lines = [f"{'Khách' if who == 'caller' else 'Bên em'}: {text}" for who, text in list(recent)[-RECENT_TURNS:] if text]
    return "\n".join(lines) or "(chưa có)"


async def repair(heard: str, *, summary: str | None = None, recent: Iterable[tuple[str, str]] = (),
                 model: Any = None) -> Repair:
    """*heard* corrected, or as it was; never raises. *recent*: (``caller`` or ``agent``, text), oldest first."""
    started = time.perf_counter()

    def done(text: str, outcome: str) -> Repair:
        return Repair(text, outcome, int((time.perf_counter() - started) * 1000))

    if not heard.strip():
        return done(heard, "unchanged")
    try:
        model = model or _model()
    except Exception:  # noqa: BLE001 - a broken config must not stop the call
        logger.warning("No transcript model; the call goes on with the rules' text", exc_info=True)
        return done(heard, "failed")
    if model is None:
        return done(heard, "off")
    prompt = load_prompt("asr_repair.md").format(products=products(), summary=(summary or "").strip() or "(chưa có)",
                                                 turns=_turns(recent), heard=heard)
    try:
        reply = await asyncio.wait_for(model.ainvoke(prompt), timeout=TIMEOUT)
    except asyncio.TimeoutError:
        logger.info("Transcript repair took over %.1f s; using the rules' text", TIMEOUT)
        return done(heard, "timeout")
    except Exception as error:  # noqa: BLE001 - the caller's words are never lost to this step
        logger.warning("Transcript repair failed (%s); using the rules' text", type(error).__name__)
        return done(heard, "failed")
    candidate = _clean(reply)
    if not faithful(heard, candidate):
        logger.info("Transcript repair strayed from what was heard; using the rules' text")
        return done(heard, "rejected")
    if candidate == heard.strip():
        return done(heard, "unchanged")
    return done(candidate, "repaired")
