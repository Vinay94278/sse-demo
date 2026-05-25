"""
rate_limiter.py
---------------
Simple in-memory concurrency limiter per session_id.

Prevents a single session from spawning unlimited parallel pipelines
and exhausting LLM token budgets or tool quotas.

Replace with Redis-backed counters for multi-pod deployments.
"""

import logging
from collections import defaultdict
from contextlib import asynccontextmanager

from fastapi import HTTPException

from app.core.settings import settings

logger = logging.getLogger(__name__)

# session_id -> count of active pipelines
_active: dict[str, int] = defaultdict(int)


@asynccontextmanager
async def concurrency_slot(session_id: str):
    """
    Async context manager that acquires a concurrency slot for session_id.
    Raises HTTP 429 if the session is already at its limit.

    Usage:
        async with concurrency_slot(session_id):
            await run_pipeline(...)
    """
    if _active[session_id] >= settings.max_concurrent_per_session:
        logger.warning(
            "Concurrency limit hit | session_id=%s active=%d",
            session_id,
            _active[session_id],
        )
        raise HTTPException(
            status_code=429,
            detail=(
                f"Maximum {settings.max_concurrent_per_session} concurrent "
                "requests allowed per session."
            ),
        )

    _active[session_id] += 1
    logger.debug(
        "Slot acquired | session_id=%s active=%d",
        session_id,
        _active[session_id],
    )
    try:
        yield
    finally:
        _active[session_id] -= 1
        logger.debug(
            "Slot released | session_id=%s active=%d",
            session_id,
            _active[session_id],
        )
