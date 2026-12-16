"""Kiểm trace Langfuse của một lượt make test: mọi lời gọi /chat có trace agent-chat gắn
sessionId=<user>:<thread>, có span TOOL, và trace không chứa giá trị bí mật nào trong .env.

Dùng: python scripts/check_traces.py <tên lượt> <từ ISO UTC> <đến ISO UTC> [...]
"""
import base64
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from init_env import ENV, values  # noqa: E402

LLM_ENV = Path(".llm.env")

env = values(ENV)
SECRETS = {v for k, v in (env | values(LLM_ENV)).items() if len(v) >= 8 and k != "LLM_MODEL" and not v.startswith("http")}
AUTH = "Basic " + base64.b64encode(f"{env['LANGFUSE_PUBLIC_KEY']}:{env['LANGFUSE_SECRET_KEY']}".encode()).decode()
SESSION = re.compile(r"^(viewer|analyst|admin|[a-z_]+):[\w.-]+$")


def get(path, **query):
    url = f"http://127.0.0.1:28109/api/public/{path}" + ("?" + urlencode(query) if query else "")
    return json.loads(urlopen(Request(url, headers={"Authorization": AUTH}), timeout=30).read())


def traces(start, end):
    page, out = 1, []
    while True:
        body = get("traces", name="agent-chat", fromTimestamp=start, toTimestamp=end, limit=100, page=page)
        out += body["data"]
        if page >= body["meta"]["totalPages"]:
            return out
        page += 1


def check(name, start, end):
    rows = traces(start, end)
    bad_session, leaks, users, tools = [], 0, Counter(), Counter()
    with_tool = 0
    for t in rows:
        session = t.get("sessionId") or ""
        if not SESSION.match(session) or session.split(":")[0] != (t.get("userId") or ""):
            bad_session.append(t["id"])
        users[t.get("userId")] += 1
        detail = get(f"traces/{t['id']}")
        names = [o["name"] for o in detail.get("observations", []) if o.get("name", "").startswith("TOOL ")]
        with_tool += bool(names)
        tools.update(n[5:] for n in names)
        text = json.dumps(detail, ensure_ascii=False)
        leaks += sum(s in text for s in SECRETS)
    ok = rows and not bad_session and not leaks and with_tool
    print(f"{name}: {start} -> {end}")
    print(f"  traces agent-chat={len(rows)}, sessions={len({t.get('sessionId') for t in rows})}, users={dict(users)}")
    print(f"  sessionId đúng dạng <user>:<thread> và khớp userId: {len(rows) - len(bad_session)}/{len(rows)}")
    print(f"  trace có span TOOL: {with_tool}; span theo tool: {dict(sorted(tools.items()))}")
    print(f"  giá trị bí mật trong trace (đối chiếu {len(SECRETS)} giá trị): {leaks}")
    print("  " + ("PASS" if ok else "FAIL"))
    return ok


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or len(args) % 3:
        sys.exit(__doc__)
    results = [check(*args[i:i + 3]) for i in range(0, len(args), 3)]
    sys.exit(0 if all(results) else 1)
