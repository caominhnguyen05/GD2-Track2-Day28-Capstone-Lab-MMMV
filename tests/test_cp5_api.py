import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services"))
sys.path.insert(0, str(ROOT / "tests"))
try:
    import langchain  # noqa: F401
    from fastapi.testclient import TestClient
    from langchain_core.messages import AIMessage
    from langgraph.checkpoint.memory import InMemorySaver
except ImportError as missing:  # host without the services image dependencies
    raise unittest.SkipTest(f"service dependencies not installed: {missing}")
from cp5_fakes import FakeGateway, FakeModel, FakeResearch, FakeSandbox

os.environ.setdefault("JWT_SECRET", "s" * 32)
os.environ.setdefault("APPROVAL_SECRET", "a" * 32)
os.environ["ANALYST_PASSWORD"] = "analyst-pass-" + "x" * 12
os.environ["VIEWER_PASSWORD"] = "viewer-pass-" + "y" * 12
import agent_api


def call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": "id-" + name}])


class ApiCase(unittest.TestCase):
    def setUp(self):
        self.gateway = FakeGateway(reply=(False, '{"request_id": "R-9", "status": "submitted"}'))
        agent_api.STATE.checkpointer = InMemorySaver()
        agent_api.STATE.gateway = self.gateway
        agent_api.STATE.sandbox = FakeSandbox()
        agent_api.STATE.research = FakeResearch()
        agent_api.STATE.model = FakeModel(messages=iter([]))  # replaced per test by script()
        self.client = self.enterContext(TestClient(agent_api.app))

    def script(self, *messages):
        agent_api.STATE.model = FakeModel(messages=iter(messages))

    def auth(self, user):
        res = self.client.post("/auth/login", json={"username": user, "password": os.environ[user.upper() + "_PASSWORD"]})
        return {"Authorization": "Bearer " + res.json()["access_token"]}

    def chat(self, user, message, thread_id=None):
        body = {"message": message} | ({"thread_id": thread_id} if thread_id else {})
        return self.client.post("/chat", json=body, headers=self.auth(user))


class Login(ApiCase):
    def test_login(self):
        res = self.client.post("/auth/login", json={"username": "analyst", "password": os.environ["ANALYST_PASSWORD"]})
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.json()["token_type"], res.json()["role"]), ("bearer", "analyst"))
        self.assertTrue(res.json()["access_token"])
        wrong = self.client.post("/auth/login", json={"username": "analyst", "password": "nope"})
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(self.client.post("/chat", json={"message": "hi"}).status_code, 401)


class Chat(ApiCase):
    def test_chat_reports_short_tool_calls(self):
        self.script(call("read_crm", account_id="C-1001"), AIMessage(content="Hạn mức 300 triệu"))
        body = self.chat("analyst", "Hạn mức của C-1001?").json()
        self.assertEqual(body["status"], "done")
        self.assertEqual(body["tool_calls"], ["read_crm"])
        self.assertEqual(body["denied_tools"], [])
        self.assertEqual(body["answer"], "Hạn mức 300 triệu")
        self.assertTrue(body["thread_id"])
        self.assertEqual(self.gateway.calls[0][0], "data-read_crm")

    def test_viewer_denied_tools_listed(self):
        self.script(call("read_erp", account_id="C-1001"), AIMessage(content="Bạn không có quyền xem đơn."))
        body = self.chat("viewer", "Đơn hàng của C-1001?").json()
        self.assertEqual(body["denied_tools"], ["read_erp"])
        self.assertEqual(self.gateway.calls, [])

    def test_approval_then_viewer_403_then_analyst_approves(self):
        self.script(call("create_credit_request", account_id="C-1001", requested_vnd=100_000_000, reason="Mở rộng"),
                    AIMessage(content="Đã tạo yêu cầu R-9"))
        first = self.chat("analyst", "Tạo yêu cầu nâng hạn mức 100 triệu cho C-1001, lý do mở rộng").json()
        self.assertEqual(first["status"], "approval_required")
        self.assertEqual(first["interrupt"]["action"], "create_credit_request")
        self.assertEqual(first["interrupt"]["account_id"], "C-1001")
        self.assertEqual(self.gateway.calls, [])
        thread = first["thread_id"]
        denied = self.client.post("/chat/resume", json={"thread_id": thread, "approve": True}, headers=self.auth("viewer"))
        self.assertEqual(denied.status_code, 403)
        done = self.client.post("/chat/resume", json={"thread_id": thread, "approve": True}, headers=self.auth("analyst"))
        self.assertEqual(done.json()["status"], "done")
        self.assertIn("create_credit_request", done.json()["tool_calls"])
        self.assertEqual([c[0] for c in self.gateway.calls], ["actions-create_credit_request"])

    def test_chat_while_approval_pending_is_409_and_keeps_request(self):
        self.script(call("create_credit_request", account_id="C-1001", requested_vnd=100_000_000, reason="Mở rộng"),
                    AIMessage(content="Đã tạo yêu cầu R-9"))
        thread = self.chat("analyst", "Tạo yêu cầu nâng hạn mức 100 triệu cho C-1001, lý do mở rộng").json()["thread_id"]
        busy = self.client.post("/chat", json={"message": "Xin chào", "thread_id": thread}, headers=self.auth("analyst"))
        self.assertEqual(busy.status_code, 409)
        done = self.client.post("/chat/resume", json={"thread_id": thread, "approve": True}, headers=self.auth("analyst"))
        self.assertEqual(done.json()["status"], "done")
        self.assertEqual([c[0] for c in self.gateway.calls], ["actions-create_credit_request"])

    def test_resume_without_pending_is_409(self):
        self.script(AIMessage(content="Chào bạn"))
        thread = self.chat("analyst", "Chào").json()["thread_id"]
        res = self.client.post("/chat/resume", json={"thread_id": thread, "approve": True}, headers=self.auth("analyst"))
        self.assertEqual(res.status_code, 409)
        res = self.client.post("/chat/resume", json={"thread_id": "never-used", "approve": True}, headers=self.auth("analyst"))
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.gateway.calls, [])

    def test_threads_are_private(self):
        self.script(AIMessage(content="Chào bạn"))
        thread = self.chat("analyst", "Chào").json()["thread_id"]
        mine = self.client.get(f"/threads/{thread}", headers=self.auth("analyst"))
        self.assertEqual(mine.status_code, 200)
        self.assertGreater(mine.json()["messages"], 0)
        self.assertTrue(mine.json()["checkpoint_id"])
        self.assertEqual(self.client.get(f"/threads/{thread}", headers=self.auth("viewer")).status_code, 404)

    def test_empty_answer_nudges_once(self):
        self.script(AIMessage(content=""), AIMessage(content="Trả lời"))
        self.assertEqual(self.chat("analyst", "Hỏi").json()["answer"], "Trả lời")
        self.script(AIMessage(content=[{"type": "text", "text": "A"}]))
        self.assertEqual(self.chat("analyst", "Hỏi").json()["answer"], "A")


class Prompt(unittest.TestCase):
    def test_prompt_requires_customer_identity(self):
        self.assertIn("nêu mã khách, tên công ty và vùng", agent_api.SYSTEM_PROMPT)

    def test_prompt_requires_lineage_for_provenance_questions(self):
        self.assertIn("hỏi dữ liệu lấy từ phiên bản hay nguồn nào thì gọi thêm get_lineage", agent_api.SYSTEM_PROMPT)

    def test_prompt_routes_research_requests_to_research_agent(self):
        self.assertIn("nhờ research agent thì phải gọi ask_research_agent", agent_api.SYSTEM_PROMPT)
        self.assertIn("gần như nguyên văn câu hỏi của người dùng", agent_api.SYSTEM_PROMPT)
        self.assertNotIn("Viết câu hỏi gửi đi đầy đủ", agent_api.SYSTEM_PROMPT)


class ToolsAndOps(ApiCase):
    def test_tools_call_rules(self):
        post = self.client.post
        self.assertEqual(post("/tools/call", json={"tool": "read_erp", "args": {}}, headers=self.auth("viewer")).status_code, 403)
        self.assertEqual(post("/tools/call", json={"tool": "nope", "args": {}}, headers=self.auth("analyst")).status_code, 404)
        self.assertEqual(post("/tools/call", json={"tool": "create_credit_request", "args": {}},
                              headers=self.auth("analyst")).status_code, 403)
        ok = post("/tools/call", json={"tool": "read_crm", "args": {"account_id": "C-1"}}, headers=self.auth("analyst"))
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["tool"], "read_crm")
        self.assertEqual(ok.json()["result"], {"request_id": "R-9", "status": "submitted"})
        py = post("/tools/call", json={"tool": "run_python", "args": {"code": "print(1)"}}, headers=self.auth("viewer"))
        self.assertEqual(py.json()["result"]["stdout"], "5050\n")

    def test_tools_call_run_python_validates_code_length(self):
        post = self.client.post
        for code in ("", "#" * 8001):
            res = post("/tools/call", json={"tool": "run_python", "args": {"code": code}}, headers=self.auth("analyst"))
            self.assertEqual(res.status_code, 422)
        missing = post("/tools/call", json={"tool": "run_python", "args": {}}, headers=self.auth("analyst"))
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(agent_api.STATE.sandbox.codes, [])
        ok = post("/tools/call", json={"tool": "run_python", "args": {"code": "#" * 8000}}, headers=self.auth("analyst"))
        self.assertEqual(ok.status_code, 200)

    def test_sandbox_probe(self):
        res = self.client.get("/sandbox/probe", headers=self.auth("viewer"))
        self.assertEqual(res.json(), {"kernel": "6.0-test", "runtime": "runc"})

    def test_metrics_exposes_names(self):
        self.script(AIMessage(content="Chào"))
        self.chat("analyst", "Chào")
        text = self.client.get("/metrics").text
        for name in ("day28_agent_chats_total", "day28_agent_chat_seconds", "day28_agent_tool_denied_total"):
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
