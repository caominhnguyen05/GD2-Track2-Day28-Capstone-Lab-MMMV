"""CP6 self-check against the running stack (make obs first): Prometheus, SLO rules, Grafana panels, Langfuse traces, alert flip."""
import base64
import json
import sys
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

from init_env import ENV, values
from lab import check, verify
from runtime import compose, http

env = values(ENV)
PROM, GRAFANA, LANGFUSE, API = 28106, 28105, 28109, 28101
ALERTS = {"ChatAvailabilityLow", "ChatLatencyHigh", "PipelineStalled", "PipelineErrors", "ScrapeDown"}


def get(port, path, user, password):
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    with urlopen(Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": "Basic " + auth}), timeout=30) as res:
        return json.loads(res.read())


def prom(path):
    return json.loads(http(PROM, path, raw=True)[1])["data"]


def firing(job):
    return any(a["labels"].get("alertname") == "ScrapeDown" and a["labels"].get("job") == job and a["state"] == "firing"
               for a in prom("/api/v1/alerts")["alerts"])


def wait(cond, seconds, what):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(5)
    raise RuntimeError(what)


def langfuse(path):
    return get(LANGFUSE, path, env["LANGFUSE_PUBLIC_KEY"], env["LANGFUSE_SECRET_KEY"])


def validate(log):
    targets = prom("/api/v1/targets")["activeTargets"]
    up = sorted(t["labels"]["job"] for t in targets if t["health"] == "up")
    check(len(targets) == 10 and len(up) == 10, f"Prometheus targets up {len(up)}/{len(targets)}: not 10/10")
    log("Prometheus 10/10 targets up: " + ", ".join(up))

    rules = [r for g in prom("/api/v1/rules")["groups"] for r in g["rules"]]
    check(ALERTS <= {r["name"] for r in rules if r["type"] == "alerting"}, "SLO alert rules not loaded")
    log(f"SLO rules loaded: {len(rules)} rules, alerts {sorted(ALERTS)}")

    board = get(GRAFANA, "/api/dashboards/uid/day28", "admin", env["GRAFANA_PASSWORD"])["dashboard"]["panels"]
    with_data = [p["title"] for p in board
                 if prom("/api/v1/query?query=" + quote(p["targets"][0]["expr"]))["result"]]
    check(len(board) >= 12 and len(with_data) >= 12,
          f"Grafana panels {len(board)}, with data {len(with_data)}; run a chat and wait one minute first")
    log(f"Grafana panels {len(board)}, with data {len(with_data)}")

    login = http(API, "/auth/login", payload={"username": "analyst", "password": env["ANALYST_PASSWORD"]})[1]
    thread = "obs-" + str(int(time.time()))
    http(API, "/chat", login["access_token"], {"message": "Hạn mức tín dụng của C-1001 là bao nhiêu?", "thread_id": thread})
    session = f"analyst:{thread}"
    wait(lambda: langfuse("/api/public/traces?sessionId=" + quote(session))["data"], 90, "no Langfuse trace for the chat")
    trace = langfuse("/api/public/traces?sessionId=" + quote(session))["data"][0]
    names = {o["name"] for o in langfuse("/api/public/observations?traceId=" + trace["id"])["data"]}
    check(trace["name"] == "agent-chat" and "CHAT" in names and any(n.startswith("TOOL ") for n in names),
          f"trace {trace['name']} spans {sorted(names)} lack CHAT or TOOL")
    log(f"Langfuse trace agent-chat sessionId={session} spans={sorted(names)}")
    check(langfuse("/api/public/traces?name=litellm-acompletion&limit=1")["data"], "no LiteLLM trace in Langfuse")
    log("Langfuse has LiteLLM trace litellm-acompletion")

    try:
        compose("stop", "pipeline")
        wait(lambda: firing("pipeline"), 150, "ScrapeDown did not fire after stopping pipeline")
        log("pipeline stopped: ScrapeDown{job=pipeline} firing")
    finally:
        compose("start", "pipeline")
    wait(lambda: not firing("pipeline"), 120, "ScrapeDown did not clear after restarting pipeline")
    log("pipeline restarted: ScrapeDown cleared")
    return True


if __name__ == "__main__":
    sys.exit(not verify("cp6-observability.txt", validate))
