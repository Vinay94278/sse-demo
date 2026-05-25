"""
queue_manager.py
----------------
Per-request asyncio.Queue registry.

Each incoming /message request gets its own queue identified by a
request_id (UUID). The pipeline pushes status/result events into the
queue; the SSE generator in the route reads from it and forwards to
the browser.

Design notes:
- In-memory only: safe for single-pod deployments.
- For multi-pod AKS, replace with Redis pub/sub (see docs/PROJECT.md).
- A background task (start_cleanup_task) sweeps stale queues every 5 min.
"""

import asyncio
import logging
import time
from typing import Dict, Tuple

from app.core.settings import settings

logger = logging.getLogger(__name__)

# Internal registry: request_id -> (queue, created_at_epoch)
_registry: Dict[str, Tuple[asyncio.Queue, float]] = {}


# --------------------------------------------------------------------------- #
# Lifecycle                                                                   #
# --------------------------------------------------------------------------- #

def create_queue(request_id: str) -> asyncio.Queue:
    """Register a new queue for request_id. Call once per /message request."""
    q: asyncio.Queue = asyncio.Queue()
    _registry[request_id] = (q, time.monotonic())
    logger.debug("Queue created | request_id=%s", request_id)
    return q


def get_queue(request_id: str) -> asyncio.Queue | None:
    """Return the queue for request_id, or None if not found."""
    entry = _registry.get(request_id)
    return entry[0] if entry else None


def cleanup_queue(request_id: str) -> None:
    """Remove a queue from the registry. Called in pipeline finally block."""
    if request_id in _registry:
        del _registry[request_id]
        logger.debug("Queue removed | request_id=%s", request_id)


# --------------------------------------------------------------------------- #
# Event publishers                                                              #
# --------------------------------------------------------------------------- #

async def push_status(request_id: str, status: str, detail: str = "") -> None:
    """
    Push a status event (visible to the user as a progress indicator).

    status  -- short machine-readable key, e.g. "thinking", "executing_tools"
    detail  -- human-readable sentence shown in the UI
    """
    q = get_queue(request_id)
    if q:
        await q.put({"type": "status", "status": status, "detail": detail})
        logger.debug("Status pushed | request_id=%s status=%s", request_id, status)


async def push_result(request_id: str, result: dict) -> None:
    """
    Push the final result event. After this the SSE stream closes.

    Pass {"error": "..."} to signal a failure to the frontend.
    """
    q = get_queue(request_id)
    if q:
        await q.put({"type": "result", "data": result})
        logger.debug("Result pushed | request_id=%s", request_id)


# --------------------------------------------------------------------------- #
# Background cleanup                                                            #
# --------------------------------------------------------------------------- #

async def _cleanup_loop() -> None:
    """Sweep queues that have outlived QUEUE_STALE_TTL_SECONDS."""
    while True:
        await asyncio.sleep(300)  # check every 5 minutes
        now = time.monotonic()
        stale = [
            rid
            for rid, (_, created_at) in _registry.items()
            if now - created_at > settings.queue_stale_ttl_seconds
        ]
        for rid in stale:
            cleanup_queue(rid)
            logger.warning("Stale queue removed | request_id=%s", rid)


def start_cleanup_task() -> asyncio.Task:
    """Schedule the cleanup loop. Called once from app lifespan."""
    return asyncio.create_task(_cleanup_loop())
