"""Call history shows the shop's clock (the business day, or the moment a tester chose), not the server's."""
from datetime import date, datetime, timedelta, timezone

from ai_agent_service.api.routes import agent_calls
from ai_agent_service.components import clock
from ai_agent_service.runtime.harness import turn_moments

REAL = datetime(2026, 12, 13, 3, 0, tzinfo=timezone.utc)


def _turn(seconds, at=None):
    return {"created_at": REAL + timedelta(seconds=seconds), "meta": {"at": at} if at else {}}


def test_a_turn_shows_the_moment_it_ran_at():
    moments = turn_moments([_turn(0, "2026-10-15T10:00:00+07:00"), _turn(5, "2026-10-20T19:30:00+07:00")])
    assert [m.isoformat() for m in moments] == ["2026-10-15T10:00:00+07:00", "2026-10-20T19:30:00+07:00"]


def test_a_consultant_reply_follows_the_last_moment_by_the_real_time_since():
    moments = turn_moments([_turn(0, "2026-10-15T10:00:00+07:00"), _turn(90)])
    assert moments[1] == clock.at("2026-10-15") + timedelta(seconds=90)


def test_an_older_call_without_moments_starts_on_its_business_day():
    moments = turn_moments([_turn(0), _turn(60)], date(2026, 10, 16))
    assert moments == [clock.at("2026-10-16"), clock.at("2026-10-16") + timedelta(minutes=1)]


def _row(**extra):
    return {"id": 1, "channel": "web", "tier": "ANON", "lane": "fast", "mode": "speak", "started_at": REAL,
            "business_day": date(2026, 10, 15), **extra}


def test_a_call_in_the_list_shows_its_first_turn_or_business_day():
    assert agent_calls._call(_row())["at"] == "2026-10-15T10:00:00+07:00"
    chosen = agent_calls._call(_row(first_at="2026-10-22T08:15:00+07:00"))
    assert chosen["at"] == "2026-10-22T08:15:00+07:00" and chosen["started_at"] == REAL.isoformat()
    assert agent_calls._call(_row(business_day=None))["at"] == REAL.isoformat()
