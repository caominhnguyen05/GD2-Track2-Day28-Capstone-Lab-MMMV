"""Langfuse tracing through its public ingestion API: one `agent-chat` trace per turn, a CHAT span and a TOOL span per tool.
Best effort: a missing or down Langfuse never fails a chat, and keys are never written to a trace or a log."""
import asyncio
from datetime import datetime, timezone
import logging
import os
import uuid

import httpx

log = logging.getLogger("tracing")
_pending: set = set()


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def batch(user: str, thread_id: str, started: float, ended: float, tools: list, outcome: str, question: str, answer: str) -> list:
    trace_id = uuid.uuid4().hex

    def event(kind, body):
        return {"id": uuid.uuid4().hex, "type": kind, "timestamp": iso(ended), "body": body}

    span = dict(traceId=trace_id, startTime=iso(started), endTime=iso(ended))
    # shortcut: tool calls carry the turn's start/end, not their own timing; add per-call timing when Turn records it.
    return [event("trace-create", dict(id=trace_id, name="agent-chat", userId=user, sessionId=f"{user}:{thread_id}",
                                       input=question, output=answer, metadata={"outcome": outcome}, tags=["day28"])),
            event("span-create", dict(span, id=uuid.uuid4().hex, name="CHAT", metadata={"outcome": outcome}))] + \
           [event("span-create", dict(span, id=uuid.uuid4().hex, name=f"TOOL {tool}")) for tool in tools]


async def send(events: list, client: httpx.AsyncClient | None = None) -> None:
    host, public, secret = (os.environ.get(k) for k in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"))
    if not (host and public and secret):
        return
    try:
        async with client or httpx.AsyncClient(timeout=5) as http:
            res = await http.post(host.rstrip("/") + "/api/public/ingestion", json={"batch": events}, auth=(public, secret))
            res.raise_for_status()
    except Exception as error:  # observability must never break the chat
        log.warning("langfuse ingestion failed: %s", type(error).__name__)


def record(*args) -> None:
    """Fire and forget from inside a running event loop."""
    task = asyncio.get_running_loop().create_task(send(batch(*args)))
    _pending.add(task)
    task.add_done_callback(_pending.discard)
