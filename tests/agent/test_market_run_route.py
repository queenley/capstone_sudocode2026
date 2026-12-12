"""Starting the market research from the admin page: one run at a time, its record shared, its failure readable."""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from ai_agent_service.api.routes import improvement as routes
from ai_agent_service.components.improvement import signals
from ai_agent_service.pipeline.improve import market


@pytest.fixture()
def admin(tmp_path, monkeypatch):
    monkeypatch.setenv("IMPROVEMENT_DIR", str(tmp_path))
    monkeypatch.setattr(routes, "staff", lambda request, roles: "admin")
    monkeypatch.setattr(routes, "_running", None)
    assert signals.home() == tmp_path
    return SimpleNamespace(state=SimpleNamespace(actor_id="u-1"))


async def _finish():
    await asyncio.wait_for(routes._running, 5)


@pytest.mark.asyncio
async def test_a_run_starts_once_and_records_what_it_drafted(admin, monkeypatch):
    gate = asyncio.Event()

    async def research(**kwargs):
        await gate.wait()
        return {"queries": 4, "products": [{"sku": "A"}, {"sku": "B"}]}

    monkeypatch.setattr(market, "research", research)
    category = (await routes.market_run(admin))["categories"][0]
    started = await routes.start_market_run(routes.ResearchRun(category=category, limit=2), admin)
    assert started["run"]["state"] == "running" and started["run"]["started_by"] == "staff:u-1"
    with pytest.raises(HTTPException) as again:
        await routes.start_market_run(routes.ResearchRun(category=category), admin)
    assert again.value.status_code == 409
    gate.set()
    await _finish()
    run = (await routes.market_run(admin))["run"]
    assert run["state"] == "done" and run["summary"] == {"queries": 4, "items": 2} and run["finished_at"]


@pytest.mark.asyncio
async def test_a_failed_run_says_why_and_frees_the_next(admin, monkeypatch):
    async def research_gaps(**kwargs):
        raise ValueError("No model for agents.market")

    monkeypatch.setattr(market, "research_gaps", research_gaps)
    await routes.start_market_run(routes.ResearchRun(kind="gaps"), admin)
    await _finish()
    run = (await routes.market_run(admin))["run"]
    assert run["state"] == "failed" and "No model" in run["error"]
    assert not routes._busy(run)


@pytest.mark.asyncio
async def test_products_need_a_category_or_skus_that_are_on_sale(admin):
    for body in (routes.ResearchRun(), routes.ResearchRun(category="khong-co-nhom-nay")):
        with pytest.raises(HTTPException) as refused:
            await routes.start_market_run(body, admin)
        assert refused.value.status_code == 422


def test_a_run_silent_for_half_an_hour_is_taken_as_dead():
    assert routes._busy({"state": "running", "started_at": "2099-01-01T00:00:00+00:00"})
    assert not routes._busy({"state": "running", "started_at": "2000-01-01T00:00:00+00:00"})
