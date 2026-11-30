"""Customer turns on a platform conversation: ``/turns`` (JSON) and ``/stream`` (SSE).

The web client's contract is unchanged (``apps/web/src/services/api.ts``):
request ``{message, selected_sku?, memory_enabled?}``; ``/stream`` emits
``start``, ``delta`` (the reply), ``done`` (the TurnResult) or ``error``.
Behind it every turn goes through the hot graph (``runtime.harness.run_turn``)
under the call's lease, as a task that survives a dropped connection, with a
keepalive comment while the model works. A ``delta`` is a sentence the guard
has passed, sent the moment it may be said (``docs/design.md`` section 4.8);
a reply that did not stream comes as one ``delta`` at the end.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, AsyncIterator, Awaitable, Callable
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from src.api.routes.shared import bearer

from ...mcp.client import dotted
from ...pipeline.hot.graph import NODES
from ...runtime import calls, harness, options, platform
from ...runtime.calls import Actor, CallError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["conversations"])

HEARTBEAT_SECONDS = 15


class CartLine(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    qty: int = Field(ge=1, le=99)
    #: The name the shop shows; from the browser, so only ever context, never trusted as a price or SKU.
    name: str | None = Field(default=None, max_length=160)


class TurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    selected_sku: str | None = Field(default=None, max_length=64)
    #: The web cart (it lives in the browser); None from channels without one, [] when it is empty.
    cart: list[CartLine] | None = Field(default=None, max_length=30)
    #: False runs the organisers' baseline: same graph, no memory (docs/design.md 9.5).
    memory_enabled: bool = True
    #: Chosen by the client so a retried turn replays the stored reply.
    turn_id: str | None = Field(default=None, min_length=1, max_length=64)
    #: Testing aid: when this message was sent, ``YYYY-MM-DDTHH:MM`` in Vietnam time (or a bare day).
    #: The agent reads stock, promotions and working hours on that moment. Ignored when
    #: ``options.client_clock_allowed()`` is off (production by default).
    sent_at: str | None = Field(default=None, max_length=40)


#: Marks a line of a customer message the customer spoke (a voice message, ``/voice-message``), not typed. Kept in
#: the stored conversation so the chat and the staff console show it as a voice message; taken off for the model.
VOICE_MARK = "🎤 "


def unmark_voice(message: str) -> tuple[str, int]:
    """The message as the customer meant it, and how many of its lines were voice messages."""
    lines = message.split("\n")
    spoken = sum(1 for line in lines if line.startswith(VOICE_MARK))
    return "\n".join(line[len(VOICE_MARK):] if line.startswith(VOICE_MARK) else line for line in lines), spoken


def voice_note(count: int) -> str:
    """Words recognised from the customer's voice messages: the model reads them as speech, not as typed text."""
    many = f"{count} tin nhắn thoại" if count > 1 else "tin nhắn thoại"
    return (f"(Khách gửi {many}; chữ ở trên do hệ thống nhận dạng giọng nói, có thể thiếu dấu hoặc nghe nhầm. "
            f"Hiểu theo ý; chỗ nào không chắc, nhất là số điện thoại, mã đơn, địa chỉ, thì hỏi lại khách.)")


def cart_note(lines: list[CartLine]) -> str:
    """The web cart as context under the customer's words; prices are quoted by the tools, never from here."""
    if not lines:
        return "(Giỏ hàng trên website của khách đang trống)"
    items = "; ".join(f"{' '.join((line.name or '').split())[:160] or line.sku} [{line.sku}] x{line.qty}"
                      for line in lines)
    # Background, not the subject: sent under every message, it read as the question, and a customer asking about
    # an order heard the cart item's price and stock first (2026-11-14).
    return (f"(Giỏ hàng trên website của khách: {items}. Chỉ là bối cảnh: chỉ nhắc khi khách hỏi về giỏ hàng hay "
            f"sản phẩm trong giỏ; khách hỏi việc khác thì trả lời đúng việc đó. Giá và tồn kho phải tra bằng công cụ.)")


async def _turn(request: Request, conversation_id: str, data: TurnRequest,
                emit: Callable[[str, str], Awaitable[None]] | None = None) -> dict[str, Any]:
    """Authorise with the conversation token, then :func:`answer_turn`."""
    arrived = getattr(request.state, "arrived", None) or time.perf_counter()
    token = bearer(request)
    conversation = await platform.authorize(request.app, conversation_id, token)
    return await answer_turn(request.app, conversation, data, arrived=arrived, emit=emit)


async def answer_turn(app: Any, conversation: platform.ConversationView, data: TurnRequest, *, arrived: float,
                      emit: Callable[[str, str], Awaitable[None]] | None = None,
                      channel_ref: str | None = None) -> dict[str, Any]:
    """Open or find the call, run the turn, project it to the platform.

    Shared by the web routes (after the token check) and the channels that own
    their conversations (Zalo: ``channel_ref`` is the sender's Zalo user id,
    the key the agent identifies them by).
    """
    conversation_id = conversation.id
    if conversation.status not in ("open", "handed_off"):
        raise HTTPException(409, "Conversation is closed")
    actor = Actor(id=f"conversation:{conversation_id}", is_staff=False)
    # Only channels that know the customer's id there pass it (web chat does not).
    extra = {"channel_ref": channel_ref} if channel_ref else {}
    row = await calls.call_for_conversation(conversation_id, conversation.channel, actor=actor, **extra)
    if conversation.customer_id and not row.get("caller_token"):
        # The customer proved this number with a one-time code: it identifies
        # them as a caller id does on the hotline (tier VERIFIED on one match).
        phone = await platform.verified_phone(app, conversation.customer_id)
        if phone:
            await calls.set_caller(int(row["id"]), phone)
            row = await calls.call_row(int(row["id"]))
    turn_id = data.turn_id or uuid.uuid4().hex
    if conversation.status == "handed_off" and row.get("mode") != "copilot":
        # A person has the conversation and the agent is not drafting for
        # them (Sales handed it over, not the agent): only record the words.
        await platform.append_messages(app, conversation_id, customer=data.message, assistant=None)
        return {**_result(row, turn_id, None, ""), "route": "HUMAN", "waiting": True}

    stored = await calls.stored_reply(row["id"], turn_id)
    if stored is not None:
        try:
            await calls.complete_memory(row, turn_id, stored)
        except CallError as error:
            raise HTTPException(error.status, str(error)) from error
        return {**_result(row, turn_id, None, stored["content"]), "replayed": True}

    try:
        sent_at = options.sent_at(data.sent_at)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    message, spoken = unmark_voice(data.message)
    if spoken:
        message = f"{message}\n{voice_note(spoken)}"
    if data.selected_sku:
        # The product the customer has open on the page is context, not their words.
        message = f"{message}\n(Khách đang xem sản phẩm {data.selected_sku})"
    if data.cart is not None:
        message = f"{message}\n{cart_note(data.cart)}"
    try:
        # A web conversation's customer is the shopper who logged in (or verified their phone):
        # the account tools read their website account. Other channels have no such account.
        account = conversation.customer_id if conversation.channel == "web" else None
        signed_in = {"account_id": str(account), "account_name": await platform.account_name(app, account)} if account else {}
        # Only a turn whose sender chose a moment carries one; the rest run on the business day.
        clock_choice = {"sent_at": sent_at} if sent_at else {}
        outcome = await harness.spawn(calls.take_turn(row, content=message, turn_id=turn_id, arrived=arrived,
                                                      actor=actor, memory=data.memory_enabled, emit=emit,
                                                      **clock_choice, **signed_in))
    except CallError as error:
        raise HTTPException(error.status, str(error)) from error
    if outcome.kind == "error":
        raise HTTPException(502, "The assistant could not answer this turn. Try again or ask for staff help.")
    # Copilot mode: the agent drafted a suggestion for the consultant and
    # says nothing itself; the consultant's reply reaches the chat from the console.
    waiting = outcome.kind == "waiting"

    state = outcome.state or {}
    await platform.append_messages(app, conversation_id, customer=data.message, assistant=outcome.content,
                                   at=harness.turn_clock(row, sent_at))
    handoff = state.get("handoff") or {}
    if handoff.get("status") == "pending" and conversation.status == "open":
        await platform.record_handoff(app, conversation_id,
                                      reason=handoff.get("reason") or "assistant_handoff", brief=handoff.get("brief") or {})
    result = {**_result(row, turn_id, outcome, outcome.content or ""), "waiting": waiting,
              # The products tools showed this call, for a channel that links them (Zalo).
              "seen_products": list(state.get("seen_products") or []),
              # The bank transfer QR this turn made, shown under the reply.
              "payment_qr": await payment_qr_for(qr_order_of(state.get("tool_results") or []))}
    tracker = getattr(app.state, "turn_tracker", None)
    if tracker is not None:
        tracker.log_turn(
            trace_id=result["trace_id"], session_id=str(row["id"]), route=result["route"], confidence=result["confidence"],
            latency_ms=int(outcome.latency.get("total_ms") or 0), tool_calls=result["tool_calls"],
            usage={"model_calls": (state.get("draft") or {}).get("model_calls") or 0},
            environment=app.state.settings.environment, router="rules",
            model=str((state.get("draft") or {}).get("model") or "unknown"),
            stage_timings=dict(outcome.latency.get("stages_ms") or {}),
            guard_blocked=not bool((state.get("guard") or {}).get("passed", True)),
            error_count=1 if (state.get("draft") or {}).get("error") else 0,
        )
    return result


def _result(row: dict[str, Any], turn_id: str, outcome: harness.Outcome | None, reply: str) -> dict[str, Any]:
    """The web client's TurnResult, built from the hot graph's state."""
    state = (outcome.state if outcome else None) or {}
    results = state.get("tool_results") or []
    guard = state.get("guard") or {}
    draft = state.get("draft") or {}
    handoff = state.get("handoff") or {}
    return {
        "reply": reply,
        "route": state.get("lane") or "unknown",
        # Lanes are chosen by rules (docs/design.md 4.3), not by a classifier.
        "confidence": 1.0 if state.get("lane") else 0.0,
        "trace_id": f"{row['id']}:{turn_id}",
        "products": _products(results, state.get("quotes") or {}),
        "references": references_of(state, reply),
        "stages": list(NODES),
        "stage_timings_ms": dict(((outcome.latency or {}) if outcome else {}).get("stages_ms") or {}),
        "tool_calls": [dotted(str(r.get("name") or "")) if "." not in str(r.get("name")) else r.get("name")
                       for r in results],
        "signals": {
            "lane": state.get("lane"),
            "route_rule": state.get("route_rule"),
            "route_reason": state.get("route_reason"),
            "tier": state.get("tier"),
            "guard_passed": guard.get("passed"),
            "guard_reasons": list((guard.get("hard") or {}).get("reasons") or []) + list((guard.get("soft") or {}).get("reasons") or []),
            "regenerations": state.get("regen_count") or 0,
            "fallback": bool(draft.get("fallback")),
            "handoff_required": handoff.get("status") == "pending",
            "used_brief_lines": ((state.get("reply") or {}).get("used_lines")) or [],
            "freshness_warnings": state.get("freshness") or [],
            "call_brief_latency_ms": state.get("call_brief_latency_ms"),
            "latency": outcome.latency if outcome else None,
            "model": draft.get("model"),
        },
    }


def references_of(state: dict[str, Any], reply: str) -> list[dict[str, str]]:
    """The manufacturer pages to show under *reply* (docs/plan/002, section 12): the links a reviewer approved with
    the knowledge entry that came first for this turn, when the documents covered the question and the assistant
    answered it. The model never writes a link; a link is shown only where the entry it belongs to answered."""
    knowledge = state.get("knowledge") or {}
    draft = state.get("draft") or {}
    if (not reply.strip() or knowledge.get("abstain") or draft.get("fallback") or state.get("lane") == "HANDOFF"
            or (state.get("handoff") or {}).get("status") == "pending"):
        return []
    first = next((hit for hit in knowledge.get("hits") or () if not hit.get("pinned")), None)
    if not first or first.get("restricted"):
        return []
    return [{"url": str(link["url"]), "domain": str(link.get("domain") or ""), "title": str(first.get("title") or "")}
            for link in first.get("references") or () if isinstance(link, dict) and link.get("url")]


def qr_order_of(results: list[dict[str, Any]]) -> str | None:
    """The order this turn's tools made a bank transfer QR for (``order_payment_qr``; ``order_create`` of an order
    paid by transfer; ``order_set_payment`` to a transfer); the last one when there are several, None when none."""
    found = None
    for result in results:
        envelope = result.get("result") or {}
        data = envelope.get("data") if envelope.get("ok") else None
        if not isinstance(data, dict) or not data.get("order_id"):
            continue
        name = str(result.get("name") or "")
        if (name in ("order.payment_qr", "order_payment_qr")
                or (name in ("order.create", "order_create", "order.set_payment", "order_set_payment")
                    and isinstance(data.get("payment_qr"), dict))):
            found = str(data["order_id"])
    return found


async def payment_qr_for(order_id: str | None) -> dict[str, Any] | None:
    """The QR the chat shows for *order_id*, read again from the shop's order, not from the tool's result: what the
    tool returned went through the model's view, where the PII vault has put a token in place of the account number.
    The tool has already checked the order is this customer's this turn."""
    if not order_id:
        return None
    from ...runtime import shop_orders

    qr = await asyncio.to_thread(shop_orders.payment_qr, order_id, trusted=(order_id,))
    # Only VietQR's own images: the URL is shown as an <img>, so nothing else may get there.
    if not qr.get("ok") or not str(qr.get("qr_url") or "").startswith("https://img.vietqr.io/"):
        return None
    return {"order_id": qr["order_id"], "amount_vnd": qr["amount"], "transfer_note": qr["content"],
            "bank_name": qr["bank_name"], "account_name": qr["account_name"], "account_no": qr["account_no"],
            "qr_url": qr["qr_url"]}


def _products(results: list[dict[str, Any]], quotes: dict[str, int]) -> list[dict[str, Any]]:
    """``catalog.search`` items in the web client's catalog shape, priced by any quote this call."""
    items: list[dict[str, Any]] = []
    for result in results:
        if result.get("name") not in ("catalog.search", "catalog_search"):
            continue
        for item in (((result.get("result") or {}).get("data") or {}).get("items") or [])[:8]:
            sku = item.get("sku")
            items.append({
                "id": sku, "name": item.get("name"), "brand": item.get("brand") or "", "category": item.get("category"),
                "description": None, "sku_code": sku, "variant": {}, "currency": "VND",
                "list_price": str(item.get("list_price_vnd") or 0),
                "sale_price": str(quotes.get(sku, item.get("list_price_vnd") or 0)),
                "available": int(item.get("stock") or 0),
            })
    return items


@router.post("/conversations/{conversation_id}/turns")
async def turn(conversation_id: UUID, data: TurnRequest, request: Request) -> dict[str, Any]:
    return await _turn(request, str(conversation_id), data)


@router.post("/conversations/{conversation_id}/stream")
async def stream(conversation_id: UUID, data: TurnRequest, request: Request) -> StreamingResponse:
    # Authorise before the stream opens, so a bad token is a plain 404, not an SSE error.
    await platform.authorize(request.app, str(conversation_id), bearer(request))
    said: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

    async def emit(kind: str, text: str) -> None:
        # The filler line said while tools run is for a voice line; the chat shows its steps instead.
        if kind == "sentence":
            said.put_nowait(("delta", text))
        elif kind == "step":
            # The shop sees the label only (runtime/steps.py): no tool name, arguments or result.
            from ...runtime import steps

            said.put_nowait(("step", steps.for_customer(json.loads(text))))

    task = harness.spawn(_turn(request, str(conversation_id), data, emit=emit))

    async def events() -> AsyncIterator[str]:
        yield "event: start\ndata: {}\n\n"
        streamed = False
        while True:
            getter = asyncio.ensure_future(said.get())
            done, _ = await asyncio.wait({task, getter}, timeout=HEARTBEAT_SECONDS, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                kind, value = getter.result()
                if kind == "step":
                    yield _event("step", value)
                    continue
                yield _event("delta", {"text": (" " if streamed else "") + value})
                streamed = True
                continue
            getter.cancel()
            if task in done:
                break
            yield ": keepalive\n\n"
        while not said.empty():
            kind, value = said.get_nowait()
            if kind == "step":
                yield _event("step", value)
                continue
            yield _event("delta", {"text": (" " if streamed else "") + value})
            streamed = True
        try:
            result = task.result()
        except HTTPException as error:
            yield _event("error", {"status": error.status_code, "message": error.detail})
            return
        except Exception:  # noqa: BLE001 - the browser needs an answer, the log keeps the detail
            logger.exception("Turn failed on conversation %s", conversation_id)
            yield _event("error", {"message": "Turn failed; retry or request staff help"})
            return
        if not streamed:
            for line in (result["reply"] or "").splitlines(keepends=True):
                yield _event("delta", {"text": line})
        yield _event("done", result)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


# ── voice messages: hold to record, as on Zalo or Messenger ──────────────────

#: A voice message is at most a minute, as on Zalo: 16-bit mono at 16 kHz, under the web proxy's 2 MB.
VOICE_RATE = 16_000
VOICE_MAX_SECONDS = 60.0


@router.post("/conversations/{conversation_id}/voice-message")
async def voice_message(conversation_id: UUID, request: Request) -> dict[str, Any]:
    """One voice message the customer recorded in the web chat, as text: ``{text, seconds}``.

    The browser decodes its recording and sends 16-bit little-endian mono PCM at 16 kHz. This only transcribes:
    the client gathers the customer's voice messages and sends them as one turn (``/stream``, each line marked
    with ``VOICE_MARK``)
    when they stop, so the assistant answers the last of several, not each. Recognised by the same recogniser and
    lexicon as a call (``components/voice/asr.py``, ``intake/lexicon.py``)."""
    conversation = await platform.authorize(request.app, str(conversation_id), bearer(request))
    if conversation.status not in ("open", "handed_off"):
        raise HTTPException(409, "Conversation is closed")
    limit = int(VOICE_MAX_SECONDS * VOICE_RATE * 2)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise HTTPException(413, f"Tin nhắn thoại dài tối đa {VOICE_MAX_SECONDS:.0f} giây")
    if not body or len(body) % 2:
        raise HTTPException(400, "The body must be 16-bit PCM samples")
    import numpy as np

    from ...components.intake.lexicon import lexicon
    from ...components.voice import asr
    from ...runtime import options

    samples = np.frombuffer(bytes(body), dtype="<i2").astype(np.float32) / 32768.0
    words = lexicon()
    try:
        heard = await asyncio.wait_for(
            asyncio.to_thread(asr.transcribe, options.voice().asr, samples, words.hotwords), timeout=asr.TIMEOUT)
    except (asyncio.TimeoutError, RuntimeError, OSError) as error:
        logger.warning("Voice message on %s not recognised: %s", conversation_id, error)
        raise HTTPException(503, "Chưa nhận dạng được tin nhắn thoại. Vui lòng thử lại hoặc nhập chữ.") from error
    text, _ = words.correct(" ".join(heard.text.split()))
    return {"text": text, "seconds": round(samples.size / VOICE_RATE, 2)}
