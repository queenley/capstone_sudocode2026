"""Gateway failures and streaming contracts, with an in-memory HTTP upstream."""
import importlib.util
import asyncio
import os
from uuid import uuid4
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from fastapi import WebSocketDisconnect
from unittest.mock import AsyncMock
from types import SimpleNamespace


@pytest.fixture
def gateway(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "")
    path = Path(__file__).parents[1] / "apps/api-gateway/src/main.py"
    spec = importlib.util.spec_from_file_location("gateway_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with TestClient(module.app) as client:
        yield module, client


def upstream(module, handler):
    module.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_proxy_keeps_patch_query_auth_and_retry_headers(gateway):
    module, client = gateway
    seen = []
    def handle(request):
        seen.append(request)
        return httpx.Response(429, json={"detail": "wait"}, headers={"Retry-After": "7"})
    upstream(module, handle)
    result = client.patch("/api/customer/me?x=1", headers={"Authorization": "Bearer test", "X-Request-ID": "req-1"}, json={"full_name": "Test"})
    assert result.status_code == 429
    assert result.headers["retry-after"] == "7"
    assert result.headers["x-request-id"] == "req-1"
    assert seen[0].method == "PATCH" and seen[0].url.query == b"x=1"
    assert seen[0].headers["authorization"] == "Bearer test"


@pytest.mark.parametrize("error,status", [(httpx.ReadTimeout("test"), 504), (httpx.ConnectError("test"), 502)])
def test_proxy_dependency_errors_are_safe(gateway, error, status):
    module, client = gateway
    def handle(_):
        raise error
    upstream(module, handle)
    result = client.get("/api/catalog")
    assert result.status_code == status
    assert "test" not in result.text


def test_payload_limit_applies_without_content_length(gateway):
    module, client = gateway
    def handle(_):
        pytest.fail("Oversized request reached upstream")
    upstream(module, handle)
    result = client.post("/api/conversations", content=iter([b"x" * (module.MAX_BODY + 1)]))
    assert result.status_code == 413


def test_local_rate_limit_is_bounded_and_explains_retry(gateway):
    module, client = gateway
    upstream(module, lambda _: httpx.Response(200, json=[]))
    for _ in range(120):
        assert client.get("/api/catalog").status_code == 200
    for _ in range(3):
        result = client.get("/api/catalog")
        assert result.status_code == 429 and result.headers["retry-after"] == "60"
    assert max(map(len, module.app.state.rate_buckets.values())) <= 121


def test_each_session_has_its_own_limit_behind_one_ip(gateway, monkeypatch):
    module, client = gateway
    monkeypatch.setattr(module, "RATE_LIMIT", 3)
    monkeypatch.setattr(module, "RATE_LIMIT_PER_IP", 5)
    upstream(module, lambda _: httpx.Response(200, json=[]))
    first, second = {"Authorization": "Bearer one"}, {"Authorization": "Bearer two"}
    assert [client.get("/api/catalog", headers=first).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert client.get("/api/catalog", headers=second).status_code == 200
    # Made-up tokens share the IP's wider limit (5 here), so changing the token does not lift it.
    assert client.get("/api/catalog", headers={"Authorization": "Bearer three"}).status_code == 200
    assert client.get("/api/catalog", headers={"Authorization": "Bearer four"}).status_code == 429


def test_dockerfile_trusts_the_load_balancer_for_the_customer_ip():
    import json

    dockerfile = (Path(__file__).parents[1] / "apps/api-gateway/Dockerfile").read_text()
    # The whole JSON CMD on its one line: Docker reads a line without a trailing backslash as its own instruction.
    cmd = next(line for line in dockerfile.splitlines() if line.startswith("CMD "))
    args = json.loads(cmd[4:])
    assert args[:2] == ["uvicorn", "main:app"] and args[-3:] == ["--proxy-headers", "--forwarded-allow-ips", "*"]


def test_stream_is_forwarded_without_reformatting(gateway):
    module, client = gateway
    data = b'event: delta\ndata: {"text":"test"}\n\nevent: done\ndata: {}\n\n'
    upstream(module, lambda _: httpx.Response(200, content=data, headers={"Content-Type": "text/event-stream"}))
    result = client.post("/api/conversations/example/stream", json={})
    assert result.content == data
    assert result.headers["content-type"].startswith("text/event-stream")


def test_voice_proxy_releases_upstream_when_browser_has_already_disconnected(gateway, monkeypatch):
    module, _ = gateway

    class Upstream:
        close_code = 1000
        close = AsyncMock()

        async def __aiter__(self):
            await asyncio.Event().wait()
            yield "never"

    upstream_ws = Upstream()
    monkeypatch.setattr(module.websockets, "connect", AsyncMock(return_value=upstream_ws))
    browser = SimpleNamespace(
        accept=AsyncMock(), receive=AsyncMock(return_value={"type": "websocket.disconnect"}),
        close=AsyncMock(side_effect=WebSocketDisconnect(1006)),
    )
    asyncio.run(module.voice_proxy(browser, "fixture"))
    upstream_ws.close.assert_awaited_once()


def test_voice_proxy_tolerates_browser_leaving_while_upstream_is_unavailable(gateway, monkeypatch):
    module, _ = gateway
    monkeypatch.setattr(module.websockets, "connect", AsyncMock(side_effect=OSError("unavailable")))
    browser = SimpleNamespace(accept=AsyncMock(), close=AsyncMock(side_effect=WebSocketDisconnect(1006)))
    asyncio.run(module.voice_proxy(browser, "fixture"))
    browser.close.assert_awaited_once_with(code=1011, reason="Upstream service is unavailable")


@pytest.mark.skipif(not os.environ.get("TEST_REDIS_URL"), reason="Requires local TEST_REDIS_URL")
def test_real_redis_rate_counter_is_bounded_and_expires(gateway, monkeypatch):
    from redis import Redis
    from redis.asyncio import Redis as AsyncRedis
    module, client = gateway
    prefix = "offline-test-" + uuid4().hex
    monkeypatch.setattr(module, "RATE_PREFIX", prefix)
    module.app.state.redis = AsyncRedis.from_url(os.environ["TEST_REDIS_URL"])
    upstream(module, lambda _: httpx.Response(200, json=[]))
    redis = Redis.from_url(os.environ["TEST_REDIS_URL"])
    try:
        for _ in range(120):
            assert client.get("/api/catalog").status_code == 200
        assert client.get("/api/catalog").status_code == 429
        keys = list(redis.scan_iter(prefix + ":*"))
        assert keys and all(0 < redis.ttl(key) <= 120 for key in keys)
    finally:
        for key in redis.scan_iter(prefix + ":*"):
            redis.delete(key)
        redis.close()


def test_a_web_chat_voice_message_goes_to_the_agent(gateway):
    module, _ = gateway
    conversation = f"api/conversations/{uuid4()}"
    assert module.upstream_for(f"{conversation}/voice-message") == module.AI_AGENT_SERVICE_URL
    assert module.upstream_for(f"{conversation}/stream") == module.AI_AGENT_SERVICE_URL
    assert module.upstream_for(f"{conversation}/messages") == module.SALES_SERVICE_URL
