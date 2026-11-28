"""The suggestion for the open question after a handoff (runtime/calls.draft_suggestion).

The hot graph drafts a suggestion only for a customer message that arrives in copilot mode, so the question that made
the assistant hand over had none and the consultant saw nothing until the customer wrote again."""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from ai_agent_service.agents import base
from ai_agent_service.runtime import calls
from ai_agent_service.runtime.calls import Actor, CallError

ACTOR = Actor(id="agent-1", is_staff=True, label="agent:agent-1")
TURNS = [
    {"turn_id": "t1", "speaker": "customer", "content": "Máy lọc AirPure X có bảo hành tận nhà không?"},
    {"turn_id": "t1", "speaker": "agent", "content": "Dạ em chuyển anh/chị cho nhân viên tư vấn ạ."},
]


class Db:
    def __init__(self, turns):
        self.turns = turns
        self.saved = None

    @asynccontextmanager
    async def __call__(self):
        yield self

    async def execute(self, sql, params=()):
        if sql.startswith("SELECT turn_id"):
            rows = list(reversed(self.turns))
            return SimpleNamespace(fetchall=_value(rows))
        if sql.startswith("UPDATE calls SET suggestion"):
            self.saved = json.loads(params[0])
            return SimpleNamespace(fetchone=_value({**row(), "suggestion": self.saved}))
        raise AssertionError(sql)


def _value(value):
    async def get():
        return value
    return get


def row(**extra):
    return {"id": 7, "ended_at": None, "mode": "copilot", "handoff_status": "accepted", "accepted_by": ACTOR.id,
            "tier": "UNKNOWN", "suggestion": None, "handoff_brief": {"next_action": "Trả lời về bảo hành"}, **extra}


@pytest.fixture
def setup(monkeypatch):
    db = Db(list(TURNS))
    prompts = []

    class Model:
        async def ainvoke(self, messages):
            prompts.append(messages)
            return SimpleNamespace(content="Dạ AirPure X được bảo hành tại nhà ở nội thành, em kiểm tra khu vực của anh/chị ạ.")

    monkeypatch.setattr(calls, "connection", db)
    monkeypatch.setattr(calls, "call_row", lambda call_id: _value(row())())
    monkeypatch.setattr(calls.vaults, "load", lambda call_id: _value(SimpleNamespace(entries={}))())
    monkeypatch.setattr(base, "model_for", lambda name: Model())
    return db, prompts


def test_drafts_a_suggestion_for_the_question_that_made_the_assistant_hand_over(setup):
    db, prompts = setup
    updated = asyncio.run(calls.draft_suggestion(7, actor=ACTOR))
    assert updated["suggestion"]["text"].startswith("Dạ AirPure X")
    assert db.saved["turn_id"] == "t1" and db.saved["drafted"] is True
    assert db.saved["warnings"][0] == calls.DRAFTED_NOTE
    sent = prompts[0][1].content
    assert "bảo hành tận nhà" in sent and "Trả lời về bảo hành" in sent


def test_nothing_to_draft_once_the_consultant_answered(setup, monkeypatch):
    db, _ = setup
    db.turns.append({"turn_id": "h1", "speaker": "human_agent", "content": "Dạ có ạ."})
    with pytest.raises(CallError, match="No customer message"):
        asyncio.run(calls.draft_suggestion(7, actor=ACTOR))


def test_only_the_consultant_holding_the_call(setup, monkeypatch):
    monkeypatch.setattr(calls, "call_row", lambda call_id: _value(row(accepted_by="someone-else"))())
    with pytest.raises(CallError, match="Accept the handoff"):
        asyncio.run(calls.draft_suggestion(7, actor=ACTOR))


def test_a_waiting_suggestion_is_kept(setup, monkeypatch):
    db, prompts = setup
    monkeypatch.setattr(calls, "call_row", lambda call_id: _value(row(suggestion={"text": "Đã có"}))())
    assert asyncio.run(calls.draft_suggestion(7, actor=ACTOR))["suggestion"]["text"] == "Đã có"
    assert prompts == [] and db.saved is None
