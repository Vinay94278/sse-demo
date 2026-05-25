"""
pipeline.py
-----------
Simulated multi-agent pipeline.

Each function represents one agent / processing step.
asyncio.sleep() stands in for real LLM / tool execution time.

In production (Solace project) replace each function body with the
actual agent call, keeping the push_status() calls at the same points.

Step execution order (nested, one inside the next):
  1. orchestrator_step        -- classifies the query
  2. incident_fetch_step      -- fetches incident details
  3. tool_execution_step      -- runs diagnostic tools (slowest)
  4. resolution_step          -- builds resolution plan
  5. rca_step                 -- performs root cause analysis
  6. format_output_step       -- formats final response

Total simulated time: 6 x STEP_SIMULATE_DELAY_SECONDS (~120s at default 20s)
"""

import asyncio
import logging

from app.core.queue_manager import push_result, push_status
from app.core.settings import settings

logger = logging.getLogger(__name__)

DELAY = settings.step_simulate_delay_seconds


# --------------------------------------------------------------------------- #
# Individual steps                                                              #
# --------------------------------------------------------------------------- #

async def orchestrator_step(request_id: str, query: str) -> dict:
    """Step 1 — Classify the incoming query and build a task plan."""
    logger.info("Step 1/6 orchestrator | request_id=%s", request_id)
    await push_status(request_id, "thinking", "Orchestrator is analysing your query.")
    await asyncio.sleep(DELAY)
    return {"intent": "incident_resolution", "query": query}


async def incident_fetch_step(request_id: str, orchestrator_output: dict) -> dict:
    """Step 2 — Fetch incident record from the ticketing system."""
    logger.info("Step 2/6 incident_fetch | request_id=%s", request_id)
    await push_status(request_id, "fetching_incident", "Fetching incident details.")
    await asyncio.sleep(DELAY)
    return {**orchestrator_output, "incident_id": "INC0099123", "priority": "P2"}


async def tool_execution_step(request_id: str, incident_data: dict) -> dict:
    """Step 3 — Run diagnostic tools (longest step; multiple sub-tools)."""
    logger.info("Step 3/6 tool_execution | request_id=%s", request_id)

    await push_status(request_id, "executing_tools", "Running log analysis tool.")
    await asyncio.sleep(DELAY)

    await push_status(request_id, "executing_tools", "Running connectivity check tool.")
    await asyncio.sleep(DELAY)

    return {**incident_data, "tool_results": {"logs": "anomaly_detected", "connectivity": "degraded"}}


async def resolution_step(request_id: str, tool_output: dict) -> dict:
    """Step 4 — Build a resolution plan from tool findings."""
    logger.info("Step 4/6 resolution | request_id=%s", request_id)
    await push_status(request_id, "building_resolution", "Building resolution plan.")
    await asyncio.sleep(DELAY)
    return {**tool_output, "resolution": "Restart service X and flush DNS cache."}


async def rca_step(request_id: str, resolution_data: dict) -> dict:
    """Step 5 — Perform root cause analysis."""
    logger.info("Step 5/6 rca | request_id=%s", request_id)
    await push_status(request_id, "deep_thinking", "Performing root cause analysis.")
    await asyncio.sleep(DELAY)
    return {**resolution_data, "root_cause": "Memory leak in service X v2.3.1"}


async def format_output_step(request_id: str, rca_data: dict) -> dict:
    """Step 6 — Format the final response payload."""
    logger.info("Step 6/6 format_output | request_id=%s", request_id)
    await push_status(request_id, "formatting", "Preparing final response.")
    await asyncio.sleep(DELAY)
    return {
        "incident_id": rca_data.get("incident_id"),
        "resolution": rca_data.get("resolution"),
        "root_cause": rca_data.get("root_cause"),
        "summary": "Incident resolved. Root cause identified and documented.",
    }


# --------------------------------------------------------------------------- #
# Pipeline orchestrator                                                         #
# --------------------------------------------------------------------------- #

async def run_pipeline(request_id: str, query: str, session_id: str) -> None:
    """
    Execute all 6 steps in sequence.

    This coroutine is launched with asyncio.create_task() so it runs
    concurrently with the SSE event_stream generator in the route.

    On success  -- pushes a result event; SSE stream closes cleanly.
    On error    -- pushes an error result event; SSE stream closes cleanly.
    On timeout  -- handled by the caller (route) via asyncio.wait_for().
    """
    logger.info(
        "Pipeline started | request_id=%s session_id=%s query='%.60s'",
        request_id,
        session_id,
        query,
    )
    try:
        step1 = await orchestrator_step(request_id, query)
        step2 = await incident_fetch_step(request_id, step1)
        step3 = await tool_execution_step(request_id, step2)
        step4 = await resolution_step(request_id, step3)
        step5 = await rca_step(request_id, step4)
        final = await format_output_step(request_id, step5)

        await push_result(request_id, final)
        logger.info("Pipeline completed | request_id=%s", request_id)

    except asyncio.CancelledError:
        # Raised when the route cancels the task on client disconnect
        logger.warning("Pipeline cancelled | request_id=%s", request_id)
        raise

    except Exception as exc:
        logger.exception("Pipeline error | request_id=%s error=%s", request_id, exc)
        await push_result(request_id, {"error": str(exc)})
