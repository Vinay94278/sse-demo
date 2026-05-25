"""
test_client.py
--------------
Manual SSE test client. Run this while the server is up to simulate
what the React frontend does.

Usage:
    # Terminal 1 — start server
    python main.py

    # Terminal 2 — run this client
    python test_client.py

The client will:
  1. Call POST /session to get a session_id.
  2. Call POST /message and consume the SSE stream.
  3. Print each status event and the final result.
"""

import json
import sys
import time

import httpx

BASE_URL = "http://localhost:8000"


def consume_sse(query: str) -> None:
    print(f"\n[client] Creating session...")
    session_resp = httpx.post(f"{BASE_URL}/session")
    session_resp.raise_for_status()
    session_id = session_resp.json()["session_id"]
    print(f"[client] session_id = {session_id}")

    print(f"[client] Sending query: '{query}'")
    start = time.time()

    with httpx.stream(
        "POST",
        f"{BASE_URL}/message",
        json={"query": query, "session_id": session_id},
        timeout=300,
    ) as resp:
        resp.raise_for_status()

        for line in resp.iter_lines():
            if not line:
                continue

            if line.startswith(": "):
                # SSE comment (heartbeat) — not visible to JS
                elapsed = round(time.time() - start, 1)
                print(f"[client] ({elapsed}s) <heartbeat>")
                continue

            if line.startswith("data: "):
                event = json.loads(line[6:])
                elapsed = round(time.time() - start, 1)

                if event["type"] == "status":
                    print(f"[client] ({elapsed}s) STATUS  [{event['status']}] {event['detail']}")

                elif event["type"] == "result":
                    if "error" in event["data"]:
                        print(f"[client] ({elapsed}s) ERROR   {event['data']['error']}")
                    else:
                        print(f"[client] ({elapsed}s) RESULT  {json.dumps(event['data'], indent=2)}")
                    break

    total = round(time.time() - start, 1)
    print(f"\n[client] Stream closed. Total time: {total}s")


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "Application is down on prod server"
    consume_sse(query)
