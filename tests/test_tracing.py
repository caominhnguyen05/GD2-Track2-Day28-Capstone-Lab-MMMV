import asyncio
from pathlib import Path
import os
import sys
import unittest

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services"))
import tracing


class TracingCase(unittest.TestCase):
    def test_batch_has_trace_chat_and_tool_spans(self):
        events = tracing.batch("analyst", "t1", 1.0, 2.5, ["read_crm", "query_gold"], "done", "hỏi", "đáp")
        self.assertEqual([e["type"] for e in events], ["trace-create", "span-create", "span-create", "span-create"])
        trace = events[0]["body"]
        self.assertEqual((trace["name"], trace["sessionId"]), ("agent-chat", "analyst:t1"))
        self.assertEqual([e["body"]["name"] for e in events[1:]], ["CHAT", "TOOL read_crm", "TOOL query_gold"])
        self.assertTrue(all(e["body"]["traceId"] == trace["id"] for e in events[1:]))

    def test_send_posts_with_basic_auth_and_never_raises(self):
        seen = []
        ok = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(207)))
        down = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
        os.environ.update(LANGFUSE_HOST="http://langfuse:3000", LANGFUSE_PUBLIC_KEY="pk", LANGFUSE_SECRET_KEY="sk")
        try:
            asyncio.run(tracing.send([{"id": "1"}], ok))
            asyncio.run(tracing.send([{"id": "1"}], down))  # a failing Langfuse must not raise
        finally:
            for key in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
                os.environ.pop(key)
        self.assertEqual(str(seen[0].url), "http://langfuse:3000/api/public/ingestion")
        self.assertTrue(seen[0].headers["authorization"].startswith("Basic "))

    def test_no_config_is_a_noop(self):
        asyncio.run(tracing.send([{"id": "1"}]))


if __name__ == "__main__":
    unittest.main()
