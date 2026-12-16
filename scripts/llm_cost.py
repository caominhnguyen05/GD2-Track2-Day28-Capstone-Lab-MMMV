"""Chi phí LLM của cả quá trình, lấy từ bảng spend của LiteLLM (nguồn sự thật của nhóm).

    python scripts/llm_cost.py            # in bảng markdown cho mục 8 của báo cáo (cần stack đang chạy: docker compose)
    python scripts/llm_cost.py --since 2026-12-15   # chỉ tính từ ngày này (UTC)

Chỉ đọc. Không in khóa: nhận diện dịch vụ qua key_alias (agent-api, research-agent, pipeline, mcp-knowledge).
"""
import argparse
import re
import sys

QUERY = """
SELECT COALESCE(k.key_alias, 'khác/đã xóa') AS service, s.model, s.call_type,
       count(*) AS requests, COALESCE(sum(s.prompt_tokens),0) AS prompt_tokens,
       COALESCE(sum(s.completion_tokens),0) AS completion_tokens, COALESCE(sum(s.spend),0) AS spend_usd,
       COALESCE(max(k.max_budget),0) AS budget_usd, count(*) FILTER (WHERE s.spend = 0 AND s.total_tokens > 0) AS zero_spend_calls
FROM "LiteLLM_SpendLogs" s
LEFT JOIN "LiteLLM_VerificationToken" k ON k.token = s.api_key
WHERE s."startTime" >= {since}
GROUP BY 1, 2, 3 ORDER BY spend_usd DESC, requests DESC;
"""


def build_query(since: str | None) -> str:
    if since and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
        raise SystemExit("--since phải có dạng YYYY-MM-DD")
    return QUERY.format(since=f"'{since}'::timestamptz" if since else "'-infinity'::timestamptz")


def render(rows: list[tuple]) -> str:
    """rows: (service, model, call_type, requests, prompt, completion, spend, budget, zero_spend_calls)."""
    out = ["| Dịch vụ | Model | Loại gọi | Lượt gọi | Token vào | Token ra | Chi phí (USD) | Ngân sách key (USD) |",
           "|---|---|---|---:|---:|---:|---:|---:|"]
    total, warn = 0.0, []
    for service, model, call_type, n, p, c, spend, budget, zero in rows:
        total += float(spend)
        out.append(f"| {service} | {model} | {call_type} | {n} | {p} | {c} | {float(spend):.4f} | {float(budget):.2f} |")
        if int(zero or 0) and call_type not in ("embedding", "aembedding"):  # psql trả chuỗi, "0" vẫn truthy
            warn.append(f"{service}/{model}: {zero} lượt có token nhưng spend = 0")
    out.append(f"| **Tổng** | | | {sum(int(r[3]) for r in rows)} | {sum(int(r[4]) for r in rows)} | "
               f"{sum(int(r[5]) for r in rows)} | **{total:.4f}** | |")
    if warn:
        out += ["", "CẢNH BÁO: có lượt gọi LLM không tính được chi phí (model chưa có trong bảng giá LiteLLM). "
                "Khai `input_cost_per_token` / `output_cost_per_token` trong infra/litellm.yaml rồi đối chiếu bảng điều khiển nhà cung cấp:"]
        out += [f"- {w}" for w in warn]
    return "\n".join(out)


def fetch(since: str | None) -> list[tuple]:
    sys.path.insert(0, __file__.rsplit("scripts", 1)[0] + "scripts")
    from runtime import sql
    raw = sql(build_query(since).replace("\n", " "), "litellm")
    return [tuple(line.split("|")) for line in raw.splitlines() if line.strip()]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since")
    args = ap.parse_args()
    print(render(fetch(args.since)))
    print("\nLưu ý: chỉ gồm lượt gọi đi qua LiteLLM; spend được ghi theo lô (~1 phút) nên chờ trước khi chốt số.")
