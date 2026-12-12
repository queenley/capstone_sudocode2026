"""mcp-knowledge: what the shop's documents say. ``docs/design.md`` section 7.

One knowledge base, three sources (``components.knowledge``):

- the organisers' policy corpus, ``policy/*.md``, one chunk per section;
- the approved FAQ and playbook entries of the version ``config/knowledge.yaml``
  names, ``data/kb/v<N>.jsonl``, copied into ``kb_chunks`` at startup with
  scope ``release`` (section 7.5), so rolling back is pointing at another
  file and restarting;
- entries a consultant saved during a demo (``kb_upsert``), scope ``demo``:
  in the database only, never exported, never counted as an improvement.

``kb_search`` is the harness's (``load_context`` searches every customer
turn, section 4.2) and the admin's; the advisor never calls it, it reads the
passages the harness put in its prompt. A restricted passage is returned with
its code and the instruction to refuse, its text only to ``admin``.

The index is built once at startup. A server started for another role sees
an entry saved through ``admin`` within :data:`REFRESH_SECONDS`, when it
notices ``kb_chunks`` changed and rebuilds (only the new passages are
embedded; the rest come from the vector cache).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, Literal

import psycopg
from psycopg.rows import dict_row

from ...components import knowledge
from ...components.knowledge import corpus, notify
from ...components.knowledge.search import Hit, KnowledgeBase, Result
from ...config.config_manager import get_knowledge_config, kb_dir
from ..server_base import SCHEMA_LOCK, Server, ToolFailure, apply_schema, current_role, database

logger = logging.getLogger(__name__)

server = Server("knowledge")

SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_chunks (
    chunk_id    TEXT PRIMARY KEY,
    source      TEXT NOT NULL CHECK (source IN ('faq', 'playbook')),
    title       TEXT NOT NULL,
    text        TEXT NOT NULL,
    situation   TEXT,
    valid_from  DATE,
    valid_to    DATE,
    provenance  JSONB NOT NULL DEFAULT '{}',
    revoked     BOOLEAN NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE kb_chunks ADD COLUMN IF NOT EXISTS scope TEXT NOT NULL DEFAULT 'demo';
ALTER TABLE kb_chunks ADD COLUMN IF NOT EXISTS persona TEXT;
ALTER TABLE kb_chunks ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE kb_chunks ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'live';
UPDATE kb_chunks SET status = 'draft' WHERE revoked AND status = 'live';
-- A database made before 'faq' was a source keeps the old CHECK, and the startup seed then fails on it.
ALTER TABLE kb_chunks DROP CONSTRAINT IF EXISTS kb_chunks_source_check;
ALTER TABLE kb_chunks ADD CONSTRAINT kb_chunks_source_check CHECK (source IN ('faq', 'playbook')) NOT VALID;
"""

#: How often a search checks whether ``kb_chunks`` changed under another process.
REFRESH_SECONDS = 10.0
#: The most passages one search returns.
MAX_K = 8

_kb: KnowledgeBase | None = None
_stamp: tuple[Any, ...] | None = None
_checked = 0.0
_rebuild_lock = asyncio.Lock()


# ── startup: the version file into kb_chunks, then the index ──────────────


def sync_release(version: int) -> int:
    """Make ``kb_chunks``' release rows exactly the entries of ``v<version>.jsonl``; demo rows are left alone."""
    entries = corpus.load_version(kb_dir(), version)
    from ...config.database import get_settings

    url, _ = get_settings().require_database_url()
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (SCHEMA_LOCK,))
        try:
            with conn.transaction():
                ids = [chunk.chunk_id for chunk in entries]
                conn.execute("DELETE FROM kb_chunks WHERE scope = 'release' AND NOT (chunk_id = ANY(%s))", (ids,))
                for chunk in entries:
                    conn.execute(
                        "INSERT INTO kb_chunks (chunk_id, source, title, text, situation, persona, valid_from, valid_to,"
                        " provenance, scope, revoked, updated_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'release', false, now()) "
                        "ON CONFLICT (chunk_id) DO UPDATE SET source = EXCLUDED.source, title = EXCLUDED.title,"
                        " text = EXCLUDED.text, situation = EXCLUDED.situation, persona = EXCLUDED.persona,"
                        " valid_from = EXCLUDED.valid_from, valid_to = EXCLUDED.valid_to,"
                        " provenance = EXCLUDED.provenance, scope = 'release', revoked = false, updated_at = now() "
                        "WHERE (kb_chunks.title, kb_chunks.text, kb_chunks.scope, kb_chunks.revoked,"
                        " kb_chunks.valid_from, kb_chunks.valid_to, kb_chunks.provenance)"
                        " IS DISTINCT FROM (EXCLUDED.title, EXCLUDED.text, 'release', false,"
                        " EXCLUDED.valid_from, EXCLUDED.valid_to, EXCLUDED.provenance)",
                        (chunk.chunk_id, chunk.source, chunk.title, chunk.text, chunk.situation, chunk.persona,
                         chunk.valid_from, chunk.valid_to, json.dumps(dict(chunk.provenance), ensure_ascii=False)),
                    )
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (SCHEMA_LOCK,))
    return len(entries)


def seed_drafts() -> int:
    """Put ``data/kb/drafts.jsonl`` into ``kb_chunks`` as drafts, unserved until a person approves them.

    An entry already there is left as it is: what an admin edited or deleted is not brought back at the next start.
    """
    from ...config.database import get_settings

    url, _ = get_settings().require_database_url()
    drafts = corpus.load_drafts(kb_dir())
    with psycopg.connect(url, autocommit=True) as conn:
        for entry in drafts:
            conn.execute(
                "INSERT INTO kb_chunks (chunk_id, source, title, text, valid_from, valid_to, provenance, scope, status,"
                " revoked) VALUES (%s, 'faq', %s, %s, %s, %s, %s, 'demo', 'draft', true) ON CONFLICT (chunk_id) DO NOTHING",
                (entry["chunk_id"], entry["title"], entry["text"], entry.get("valid_from"), entry.get("valid_to"),
                 json.dumps({key: entry[key] for key in ("campaign", "applies_to", "cites") if key in entry},
                            ensure_ascii=False)),
            )
    return len(drafts)


ROWS = ("SELECT chunk_id, source, title, text, situation, persona, valid_from, valid_to, provenance, scope "
        "FROM kb_chunks WHERE NOT revoked ORDER BY chunk_id")
STAMP = "SELECT count(*) AS n, max(updated_at) AS at FROM kb_chunks"


def prepare() -> KnowledgeBase:
    """Build the index before serving, so the first customer turn does not wait for the model to load."""
    global _kb, _stamp, _checked
    from ...config.database import get_settings

    url, _ = get_settings().require_database_url()
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        rows = conn.execute(ROWS).fetchall()
        stamp = conn.execute(STAMP).fetchone()
    _kb = knowledge.build([_row_chunk(row) for row in rows])
    _stamp, _checked = (stamp["n"], stamp["at"]), time.monotonic()
    return _kb


def _row_chunk(row: dict[str, Any]) -> corpus.Chunk:
    entry = {**(row.get("provenance") or {}), **{k: row[k] for k in ("chunk_id", "source", "title", "text", "situation",
                                                                      "persona", "valid_from", "valid_to")}}
    return corpus.entry_chunk(entry, doc=f"kb_chunks:{row['scope']}")


async def _stored() -> tuple[list[corpus.Chunk], tuple[Any, ...]]:
    """The entries in force, and a stamp that changes whenever they do."""
    pool = await database()
    async with pool.connection() as conn:
        rows = await (await conn.execute(ROWS)).fetchall()
        stamp = await (await conn.execute(STAMP)).fetchone()
    return [_row_chunk(row) for row in rows], (stamp["n"], stamp["at"])


async def _stamp_now() -> tuple[Any, ...]:
    pool = await database()
    async with pool.connection() as conn:
        row = await (await conn.execute(STAMP)).fetchone()
    return row["n"], row["at"]


_listener: asyncio.Task[None] | None = None


def mark_stale() -> None:
    """``kb:changed`` arrived (components/knowledge/notify.py): the next search checks the stamp at once."""
    global _checked
    _checked = 0.0


async def base() -> KnowledgeBase:
    """The index, rebuilt when ``kb_chunks`` changed since it was built."""
    global _kb, _stamp, _checked, _listener
    if _listener is None or _listener.done():
        _listener = asyncio.create_task(notify.listen(mark_stale))
    now = time.monotonic()
    if _kb is not None and now - _checked < REFRESH_SECONDS:
        return _kb
    async with _rebuild_lock:
        if _kb is not None and time.monotonic() - _checked < REFRESH_SECONDS:
            return _kb
        stamp = await _stamp_now() if _kb is not None else None
        if _kb is None or stamp != _stamp:
            entries, _stamp = await _stored()
            _kb = await asyncio.to_thread(knowledge.build, entries)
            logger.info("Knowledge base: %d chunks, %s retrieval", len(_kb.chunks), _kb.mode)
        _checked = time.monotonic()
    return _kb


# ── tools ─────────────────────────────────────────────────────────────────


def hit_view(hit: Hit, *, reveal: bool) -> dict[str, Any]:
    chunk = hit.chunk
    return {
        "chunk_id": chunk.chunk_id,
        "doc": chunk.doc,
        "source": chunk.source,
        "title": chunk.title,
        "text": None if chunk.restricted and not reveal else chunk.text,
        "restricted": chunk.restricted,
        "instruction": hit.instruction,
        "redirect": hit.redirect,
        "changelog": list(chunk.changelog),
        "situation": chunk.situation,
        "campaign": chunk.campaign,
        "for_product": hit.for_product,
        "pinned": hit.pinned,
        "rank": hit.rank,
        "score": hit.score,
        "cosine": hit.cosine,
        "coverage": hit.coverage,
        "absence": hit.absence,
        # Manufacturer pages a reviewer chose for a customer (docs/plan/002, section 12). Not in what the advisor
        # reads (agents/advisor.py, _knowledge_block): the web chat shows them under the reply.
        "references": list(chunk.provenance.get("references") or []),
    }


def result_view(result: Result, *, reveal: bool, threshold: float) -> dict[str, Any]:
    return {
        "query": result.query,
        "mode": result.mode,
        "version": get_knowledge_config().version,
        "hits": [hit_view(hit, reveal=reveal) for hit in result.hits],
        "top_score": result.top_score,
        "threshold": threshold,
        "abstain": result.abstain,
        "reason": result.reason,
        "changelog": [{"chunk_id": c.chunk_id, "title": c.title, "text": c.text} for c in result.changelog.values()],
        "withheld": list(result.withheld),
        "explains": list(result.explains),
        "version_differs": list(result.version_differs),
        "searched": result.searched,
        "spelling": dict(result.spelling),
    }


@server.tool(roles={"harness", "admin"}, name="kb_search")
async def kb_search(
    query: str,
    k: int = 5,
    on: str | None = None,
    order_date: str | None = None,
    situation: str | None = None,
    other_order_dates: list[str] | None = None,
    about: list[str] | None = None,
    include: list[str] | None = None,
) -> dict[str, Any]:
    """Search the shop's policies, FAQ and playbook for what applies to a question.

    Returns the best passages in force with their scores and flags (restricted,
    an absence), whether the documents do not cover the question (``abstain``
    and why), the changelog entries the passages cite, the ids withheld as not
    in force, and any other order on which a passage would not hold.

    Args:
        query: The customer's question in their own words.
        k: How many passages to return, at most 8.
        on: The day of the call, YYYY-MM-DD: which version of a policy is in force.
        order_date: When the question is about an order already placed, the day it was placed; it decides the version instead (CL-01).
        situation: The call's situation, to prefer the playbook entry written for it.
        other_order_dates: The customer's other order days, when the question names no order.
        about: The SKUs this call is on: entries for them are preferred, entries for other products left out.
        include: Section ids returned after the ranked passages whatever their rank, when public and in force.
    """
    if not query.strip():
        raise ToolFailure("BAD_REQUEST", "An empty query has no passages")
    kb = await base()
    result = kb.search(query, k=max(1, min(k, MAX_K)), on=on, order_date=order_date, situation=situation,
                       other_order_dates=other_order_dates or (), about=about or (), include=include or ())
    settings = kb.settings
    threshold = settings.abstain_cosine if kb.mode == "hybrid" else settings.abstain_coverage
    return result_view(result, reveal=current_role() == "admin", threshold=threshold)


@server.tool(roles={"admin"}, name="kb_upsert")
async def kb_upsert(
    source: Literal["faq", "playbook"],
    title: str,
    text: str,
    situation: str | None = None,
    persona: str | None = None,
    chunk_id: str | None = None,
    provenance: dict[str, Any] | None = None,
    revoke: bool = False,
    valid_from: str | None = None,
    valid_to: str | None = None,
    campaign: str | None = None,
    applies_to: list[str] | None = None,
) -> dict[str, Any]:
    """Add, replace or revoke one FAQ or playbook entry saved during a demo, after a person approved it.

    A demo entry lives in the database only; what counts as the system's
    improvement is what a release file holds (section 7.5).

    Args:
        source: faq or playbook.
        title: The question, or the situation it handles.
        text: The answer, or the entry.
        situation: For a playbook entry, its situation from config/situations.yaml.
        persona: For a playbook entry, the kind of customer it is for.
        chunk_id: Omit to add; give it to replace or revoke.
        provenance: call_id and turn of the answer, the passages it cites, who approved it.
        revoke: True to switch the entry off.
        valid_from: First day the entry holds, YYYY-MM-DD; a campaign's promotion gives it when omitted.
        valid_to: Last day the entry holds; a campaign that is not a promotion must give it.
        campaign: A promotion's code, or the campaign's own name.
        applies_to: What it is about, as promotions.json writes it: SKU-AP-X, category:gia-dung, *.
    """
    global _checked
    if not text.strip() or not title.strip():
        raise ToolFailure("BAD_REQUEST", "An entry needs a title and text")
    chunk_id = chunk_id or f"{source.upper()}-{uuid.uuid4().hex[:8]}"
    provenance = {**(provenance or {}), **({"campaign": campaign} if campaign else {}),
                  **({"applies_to": applies_to} if applies_to else {})}
    try:
        corpus.with_campaigns([corpus.entry_chunk({**provenance, "chunk_id": chunk_id, "source": source, "title": title,
                                                   "text": text, "valid_from": valid_from, "valid_to": valid_to},
                                                  doc="kb_upsert")], knowledge.promotions())
    except ValueError as error:
        raise ToolFailure("BAD_REQUEST", str(error)) from error
    pool = await database()
    async with pool.connection() as conn:
        cursor = await conn.execute("SELECT scope FROM kb_chunks WHERE chunk_id = %s", (chunk_id,))
        existing = await cursor.fetchone()
        if existing and existing["scope"] == "release":
            raise ToolFailure("FORBIDDEN", f"{chunk_id} belongs to a release file; change the file instead")
        await conn.execute(
            "INSERT INTO kb_chunks (chunk_id, source, title, text, situation, persona, valid_from, valid_to, provenance,"
            " scope, status, revoked, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'demo', %s, %s, now()) "
            "ON CONFLICT (chunk_id) DO UPDATE SET title = EXCLUDED.title, text = EXCLUDED.text,"
            " situation = EXCLUDED.situation, persona = EXCLUDED.persona, valid_from = EXCLUDED.valid_from,"
            " valid_to = EXCLUDED.valid_to, provenance = EXCLUDED.provenance,"
            " status = EXCLUDED.status, revoked = EXCLUDED.revoked, updated_at = now()",
            (chunk_id, source, title, text, situation, persona, valid_from, valid_to,
             json.dumps(provenance, ensure_ascii=False), "draft" if revoke else "live", revoke),
        )
    _checked = 0.0  # this process rebuilds on its next search
    await notify.publish(f"kb_upsert {chunk_id}")  # and every other one, now rather than within ten seconds
    return {"chunk_id": chunk_id, "revoked": revoke, "scope": "demo"}


if __name__ == "__main__":
    apply_schema(SCHEMA)
    synced = sync_release(get_knowledge_config().version)
    seed_drafts()
    built = prepare()
    logger.info("Knowledge version %d: %d approved entries; %d chunks, %s retrieval",
                get_knowledge_config().version, synced, len(built.chunks), built.mode)
    server.run()
