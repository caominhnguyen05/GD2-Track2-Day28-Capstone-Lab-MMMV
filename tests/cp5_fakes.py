"""Test doubles for the CP5 agent: gateway, sandbox, research agent and a scripted chat model."""
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel

GATEWAY_NAMES = ["actions-create_credit_request", "knowledge-search_documents", "knowledge-get_document",
                 "data-describe_dataset", "data-read_crm", "data-read_erp", "data-query_gold", "data-get_lineage"]
SCHEMA = {"type": "object", "properties": {"account_id": {"type": "string"}, "query": {"type": "string"},
                                           "limit": {"type": "integer"}, "category": {"type": "string"}}}


def catalog():
    return [dict(name=n, short=n.split("-", 1)[1], description="test tool " + n, schema=dict(SCHEMA))
            for n in GATEWAY_NAMES]


class FakeGateway:
    def __init__(self, reply=(False, '{"ok": true}')):
        self.reply = reply
        self.calls = []

    async def tools_for(self, role, jwt):
        return catalog()

    async def call(self, full_name, args, jwt):
        self.calls.append((full_name, dict(args), jwt))
        return self.reply(args) if callable(self.reply) else self.reply


class FakeSandbox:
    def __init__(self, result=None, error=None):
        self.result = result or {"exit_code": 0, "timed_out": False, "stdout": "5050\n", "stderr": "",
                                 "oom_killed": False, "runtime": "runc", "seconds": 0.2}
        self.error = error
        self.codes = []

    async def run(self, code):
        self.codes.append(code)
        if self.error:
            raise self.error
        return self.result

    async def probe(self):
        return {"kernel": "6.0-test", "runtime": "runc"}


class FakeResearch:
    def __init__(self, error=None):
        self.error = error

    async def ask(self, question):
        if self.error:
            raise self.error
        return "Trần sme 400 triệu [DOC-CREDIT-02]"


class FakeModel(GenericFakeChatModel):
    """Scripted model: returns the next AIMessage on every call; tools are accepted and ignored."""

    def bind_tools(self, tools, **kwargs):
        return self
