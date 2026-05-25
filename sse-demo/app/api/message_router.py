"""
message_router.py
-----------------
Provides the /message endpoint.

Flow:
  1. Validate request (Pydantic).
  2. Check concurrency limit for session_id.
  3. Create a per-request asyncio.Queue.
  4. Launch run_pipeline() as a background task (non-blocking).
  5. Return a StreamingResponse that reads from the queue and emits
     Server-Sent Events until a result event arrives or the pipeline times out.

Key SSE mechanics:
  - "X-Accel-Buffering: no" header tells Nginx to stop buffering and
    forward chunks immediately (response header, no Nginx config needed).
  - A heartbeat comment (": heartbeat") is emitted every N seconds while
    the queue is idle, resetting Nginx's proxy_read_timeout counter.
  - Client disconnect is detected inside the heartbeat loop; the pipeline
    task is cancelled to stop burning LLM tokens.
"""

import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.agents.pipeline import run_pipeline
from app.core.queue_manager import cleanup_queue, create_queue, get_queue
from app.core.rate_limiter import concurrency_slot
from app.core.settings import settings
from app.models.schemas import MessageRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/message", tags=["message"])


@router.post("", summary="Send a query and receive SSE status + result")
async def message(req: MessageRequest, request: Request) -> StreamingResponse:
    """
    Accept a user query and stream progress events back via SSE.

    The response Content-Type is text/event-stream.
    Each event is a JSON-encoded dict with a "type" key:

      {"type": "status", "status": "<key>", "detail": "<human text>"}
      {"type": "result", "data": { ... }}          -- success
      {"type": "result", "data": {"error": "..."}} -- failure
    """
    request_id = str(uuid.uuid4())
    logger.info(
        "Request received | request_id=%s session_id=%s",
        request_id,
        req.session_id,
    )

    # Concurrency check raises HTTP 429 if session is over limit
    async with concurrency_slot(req.session_id):

        create_queue(request_id)

        # Pipeline runs concurrently — does NOT block the SSE generator
        pipeline_task: asyncio.Task = asyncio.create_task(
            asyncio.wait_for(
                run_pipeline(request_id, req.query, req.session_id),
                timeout=settings.pipeline_timeout_seconds,
            )
        )

        async def event_stream():
            """
            Generator consumed by StreamingResponse.

            Reads events from the queue and yields SSE-formatted strings.
            Emits a heartbeat comment when idle to keep the connection alive.
            """
            q = get_queue(request_id)
            try:
                while True:
                    # Wait up to heartbeat_interval for the next event
                    try:
                        event = await asyncio.wait_for(
                            q.get(),
                            timeout=settings.queue_heartbeat_interval_seconds,
                        )
                    except asyncio.TimeoutError:
                        # No event yet — check for client disconnect first
                        if await request.is_disconnected():
                            logger.warning(
                                "Client disconnected | request_id=%s", request_id
                            )
                            pipeline_task.cancel()
                            return

                        # Send SSE comment — invisible to JS but resets Nginx timer
                        yield ": heartbeat\n\n"
                        continue

                    # Yield the event to the browser
                    yield f"data: {json.dumps(event)}\n\n"

                    # Result event (success or error) signals end of stream
                    if event.get("type") == "result":
                        break

            except asyncio.CancelledError:
                logger.warning(
                    "SSE generator cancelled | request_id=%s", request_id
                )
            finally:
                cleanup_queue(request_id)
                logger.info(
                    "SSE stream closed | request_id=%s", request_id
                )

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                # Nginx: forward chunks immediately without buffering
                "X-Accel-Buffering": "no",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
