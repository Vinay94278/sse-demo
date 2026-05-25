# SSE Demo — Project Documentation

## Purpose

This project is a self-contained proof-of-concept that demonstrates how to solve
the Nginx 60-second proxy read timeout problem for long-running multi-agent
pipelines using Server-Sent Events (SSE) and asyncio queues.

It simulates the Solace agentic incident resolution pipeline with 6 sequential
steps, each taking 20 seconds, for a total execution time of approximately 120
seconds — well beyond the default Nginx timeout.

---

## Problem Statement

    Frontend (React) --> Nginx ingress --> FastAPI /message --> Agents (~120s)

    Nginx proxy_read_timeout = 60s (default, cannot be changed via config)
    Pipeline completes at 120s
    Nginx kills the connection at 60s
    Frontend shows error even though backend succeeds

---

## Solution

    1. /message returns a StreamingResponse (SSE) instead of a plain JSON response.
    2. An asyncio.Queue is created per request. The pipeline pushes status events
       into it as each agent step completes.
    3. The SSE generator reads from the queue and yields events to the browser.
    4. Every 5 seconds of queue silence, a heartbeat comment is sent:  ": heartbeat"
       This is invisible to JavaScript but resets Nginx's read timeout counter.
    5. The response header "X-Accel-Buffering: no" tells Nginx to stop buffering
       and forward each chunk immediately. This is set in FastAPI code — no Nginx
       config file change is required.

---

## Folder Structure

    sse-demo/
    |
    |-- main.py                      Entry point. Creates app, starts uvicorn.
    |-- requirements.txt
    |-- .env                         Environment variable defaults.
    |-- Dockerfile
    |-- docker-compose.yml
    |-- test_client.py               Manual SSE client (simulates browser).
    |
    |-- app/
    |   |-- app.py                   FastAPI factory, CORS, lifespan.
    |   |
    |   |-- core/
    |   |   |-- settings.py          Pydantic-settings config (reads .env).
    |   |   |-- logging_config.py    Structured logging setup.
    |   |   |-- queue_manager.py     Per-request asyncio.Queue registry + cleanup.
    |   |   |-- rate_limiter.py      Per-session concurrency cap.
    |   |
    |   |-- api/
    |   |   |-- session_router.py    POST /session  — returns UUID session_id.
    |   |   |-- message_router.py    POST /message  — SSE stream endpoint.
    |   |
    |   |-- agents/
    |   |   |-- pipeline.py          6 simulated agent steps with sleep delays.
    |   |
    |   |-- models/
    |       |-- schemas.py           Pydantic request/response models.
    |
    |-- tests/
    |   |-- test_endpoints.py        Pytest integration tests (delay patched to 1s).
    |
    |-- docs/
        |-- PROJECT.md               This file.

---

## SSE Event Format

All events sent to the browser follow this structure:

    data: {"type": "status", "status": "<key>", "detail": "<human text>"}

    data: {"type": "result", "data": { ... }}        -- success
    data: {"type": "result", "data": {"error": "..."}} -- failure

Status keys emitted by the pipeline:

    thinking            Orchestrator is classifying the query.
    fetching_incident   Incident details are being retrieved.
    executing_tools     Diagnostic tools are running (may emit multiple times).
    building_resolution Resolution plan is being constructed.
    deep_thinking       Root cause analysis is in progress.
    formatting          Final response is being prepared.

---

## Configuration (.env)

    APP_ENV=development
    APP_HOST=0.0.0.0
    APP_PORT=8000
    LOG_LEVEL=info
    PIPELINE_TIMEOUT_SECONDS=180      Hard timeout on the full pipeline.
    STEP_SIMULATE_DELAY_SECONDS=20    Delay per agent step (set to 1 for tests).
    MAX_CONCURRENT_PER_SESSION=2      Max parallel /message calls per session.
    QUEUE_HEARTBEAT_INTERVAL_SECONDS=5
    QUEUE_STALE_TTL_SECONDS=300       Queues older than this are swept.

---

## How to Run

### Option 1 — Local Python

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt

    python main.py
    # Server starts on http://localhost:8000

    # In another terminal, run the manual SSE client:
    python test_client.py "Application is down on prod"

### Option 2 — Docker

    docker compose up --build

### Option 3 — Reduced delay for quick testing

Set STEP_SIMULATE_DELAY_SECONDS=2 in .env and each step will take 2s,
total pipeline ~12s.

---

## API Reference

### POST /session

Creates a new session.

Request: (no body)

Response:
    {
      "session_id": "3f7a2b1c-..."
    }

---

### POST /message

Submits a query and receives a Server-Sent Event stream.

Request body:
    {
      "query": "Application is down on prod server",
      "session_id": "3f7a2b1c-..."
    }

Response: text/event-stream

    data: {"type": "status", "status": "thinking", "detail": "Orchestrator is analysing your query."}

    data: {"type": "status", "status": "fetching_incident", "detail": "Fetching incident details."}

    data: {"type": "status", "status": "executing_tools", "detail": "Running log analysis tool."}

    data: {"type": "status", "status": "executing_tools", "detail": "Running connectivity check tool."}

    data: {"type": "status", "status": "building_resolution", "detail": "Building resolution plan."}

    data: {"type": "status", "status": "deep_thinking", "detail": "Performing root cause analysis."}

    data: {"type": "status", "status": "formatting", "detail": "Preparing final response."}

    data: {"type": "result", "data": {"incident_id": "INC0099123", "resolution": "...", "root_cause": "...", "summary": "..."}}

---

### GET /health

    {"status": "ok", "env": "development"}

---

## React Integration (useMessageStream hook)

    const { sendMessage, status, statusDetail, result, loading, error } = useMessageStream();

    // On user submit:
    sendMessage(query, sessionId);

    // In JSX:
    {loading && <StatusIndicator status={status} detail={statusDetail} />}
    {result  && <ResultCard data={result} />}
    {error   && <ErrorBanner message={error} />}

Status keys map to UI labels:

    thinking            "Thinking..."
    fetching_incident   "Fetching incident details..."
    executing_tools     "Executing tools..."
    building_resolution "Building resolution plan..."
    deep_thinking       "Deep thinking..."
    formatting          "Preparing response..."

---

## Known Limitations and Production Concerns

### Multi-Pod (AKS) — Critical

The asyncio.Queue lives in memory inside one pod. If Nginx load-balances
the SSE generator request to a different pod than the pipeline request,
the queue lookup returns None and the stream breaks silently.

Short-term fix (add to Helm chart ingress.yaml):

    annotations:
      nginx.ingress.kubernetes.io/affinity: "cookie"
      nginx.ingress.kubernetes.io/session-cookie-name: "solace-sse"
      nginx.ingress.kubernetes.io/session-cookie-max-age: "300"

Long-term fix: replace queue_manager.py with Redis pub/sub.

### Client Disconnect

Handled in message_router.py. When request.is_disconnected() returns
True during a heartbeat interval, the pipeline task is cancelled to
stop burning LLM tokens.

### Hard Pipeline Timeout

Controlled by PIPELINE_TIMEOUT_SECONDS (default 180s). If the pipeline
exceeds this, asyncio.wait_for raises TimeoutError, which is caught and
turned into an error result event.

### Rate Limiting

Controlled by MAX_CONCURRENT_PER_SESSION (default 2). Enforced in
rate_limiter.py. Returns HTTP 429 when exceeded.
For production, move to Redis-backed counters or use APIM policies.

### No Authentication

This demo has no JWT middleware. In production, add your Entra ID
JWT verification as a FastAPI dependency on the /message route.

---

## Running Tests

    pip install pytest pytest-asyncio httpx
    pytest tests/ -v

Tests patch STEP_SIMULATE_DELAY_SECONDS=1 so the full pipeline runs
in approximately 6 seconds.

---

## Future Work

- Replace in-memory queue with Redis pub/sub for multi-pod support.
- Add Entra ID JWT middleware.
- Add OpenTelemetry span propagation so request_id ties into Databricks traces.
- Handle human-in-the-loop pauses by splitting the stream into two phases:
  Phase 1 runs until HITL pause and closes the stream.
  Phase 2 resumes on a new SSE connection after approval.
