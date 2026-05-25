"""
test_endpoints.py
-----------------
Integration tests using httpx AsyncClient with a fast simulated pipeline.

The STEP_SIMULATE_DELAY_SECONDS env var is patched to 1s so tests
complete in ~6s instead of ~120s.
"""

import json
import os

import pytest
import pytest_asyncio

os.environ["STEP_SIMULATE_DELAY_SECONDS"] = "1"
os.environ["QUEUE_HEARTBEAT_INTERVAL_SECONDS"] = "1"
os.environ["PIPELINE_TIMEOUT_SECONDS"] = "30"

from httpx import ASGITransport, AsyncClient

from app.app import create_app


@pytest.fixture
def app():
    return create_app()


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_create_session(client):
    resp = await client.post("/session")
    assert resp.status_code == 200
    data = resp.json()
    assert "session_id" in data
    assert len(data["session_id"]) == 36  # UUID format


@pytest.mark.asyncio
async def test_message_sse_stream(client):
    """
    Consume the full SSE stream and verify:
    - At least one status event is received.
    - The final event is a result event with expected keys.
    """
    session_resp = await client.post("/session")
    session_id = session_resp.json()["session_id"]

    events = []

    async with client.stream(
        "POST",
        "/message",
        json={"query": "Test incident resolution", "session_id": session_id},
        timeout=60,
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]

        async for line in resp.aiter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                events.append(event)
                if event["type"] == "result":
                    break

    status_events = [e for e in events if e["type"] == "status"]
    result_events = [e for e in events if e["type"] == "result"]

    assert len(status_events) >= 1, "Expected at least one status event"
    assert len(result_events) == 1, "Expected exactly one result event"

    result_data = result_events[0]["data"]
    assert "incident_id" in result_data
    assert "resolution" in result_data
    assert "root_cause" in result_data
    assert "error" not in result_data


@pytest.mark.asyncio
async def test_message_missing_session_id(client):
    resp = await client.post("/message", json={"query": "hello"})
    assert resp.status_code == 422  # Pydantic validation error
