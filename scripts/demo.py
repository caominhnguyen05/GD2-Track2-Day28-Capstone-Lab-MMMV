"""Demo end-to-end theo một khách (rubric F): đổi CRM -> Gold tăng version -> hỏi agent -> tạo yêu cầu -> chưa ghi ERP
-> duyệt -> đúng 1 dòng -> mở trace cùng thread. Dừng chờ Enter giữa các bước (bỏ bằng --no-pause).

    make demo                       # chọn ngẫu nhiên một khách active
    python3.11 scripts/demo.py --account C-1098 --restore

Chạy trên hệ đang chạy đủ 22 container (make up && make obs). Sửa dữ liệu lab thật: hạn mức giảm 1 triệu và thêm một
yêu cầu `submitted`. --restore trả hạn mức về giá trị cũ ở cuối (yêu cầu đã duyệt vẫn giữ, đúng như nghiệp vụ).
"""
import argparse
import json
import random
import time
import uuid
from urllib.parse import quote

from init_env import ENV, values
from runtime import http, sql

env = values(ENV)
API, PIPELINE = 28101, 28116
PAUSE = True


def step(title):
    print(f"\n=== {title}")
    if PAUSE:
        input("(Enter để tiếp tục) ")


def login(user):
    return http(API, "/auth/login", payload={"username": user, "password": env[f"{user.upper()}_PASSWORD"]})[1]["access_token"]


def gold(account):
    version = http(PIPELINE, "/publication", env["PIPELINE_TOKEN"])[1]["gold_version"]
    status, facts = http(PIPELINE, f"/facts/{account}", env["PIPELINE_TOKEN"], allowed=(200, 404))
    return version, (facts if status == 200 else None)


def erp_rows(account):
    return int(sql(f"SELECT count(*) FROM erp.credit_requests WHERE account_id='{account}';"))


def main():
    global PAUSE
    args = argparse.ArgumentParser()
    args.add_argument("--account")
    args.add_argument("--no-pause", action="store_true")
    args.add_argument("--restore", action="store_true", help="trả hạn mức CRM về giá trị cũ ở cuối")
    opts = args.parse_args()
    PAUSE = not opts.no_pause

    account = opts.account or random.choice(sql(
        "SELECT id FROM crm.accounts WHERE status='active' AND credit_vnd >= 50000000;").split())
    old_credit = int(sql(f"SELECT credit_vnd FROM crm.accounts WHERE id='{account}';"))
    old_updated = sql(f"SELECT updated_at FROM crm.accounts WHERE id='{account}';")
    version, facts = gold(account)
    step(f"1. Trạng thái ban đầu của {account}")
    print(f"CRM credit_vnd = {old_credit:,}; Gold gold_version = {version}; /facts credit_vnd = "
          f"{facts and facts.get('credit_vnd')}")

    new_credit = old_credit - 1_000_000
    step(f"2. Đổi hạn mức CRM hợp lệ: {old_credit:,} -> {new_credit:,} (CDC -> Kafka -> Bronze/Silver/Gold)")
    sql(f"UPDATE crm.accounts SET credit_vnd={new_credit}, updated_at=now() WHERE id='{account}';")
    start = time.monotonic()
    while time.monotonic() - start < 240:
        current, facts = gold(account)
        if current > version and facts and facts.get("credit_vnd") == new_credit:
            break
        time.sleep(5)
    else:
        raise SystemExit("Gold chưa công bố giá trị mới sau 240 giây. Kiểm tra DAG day28_cdc ở http://127.0.0.1:28102")
    print(f"Gold v{version} -> v{current} sau {time.monotonic() - start:.0f} giây; /facts credit_vnd = {facts['credit_vnd']:,}")

    analyst = login("analyst")
    thread = "demo-" + uuid.uuid4().hex[:8]
    step("3. Hỏi agent (analyst), đối chiếu với Gold")
    reply = http(API, "/chat", analyst, {"thread_id": thread,
                 "message": f"Hạn mức tín dụng hiện tại của {account} là bao nhiêu, theo phiên bản Gold nào?"})[1]
    print(f"tool_calls={reply['tool_calls']}\n{reply['answer']}")

    amount = max(10, new_credit // 1_000_000 // 10) * 1_000_000
    before = erp_rows(account)
    step(f"4. Đề nghị nâng hạn mức {amount:,} VND trong cùng thread")
    pending = http(API, "/chat", analyst, {"thread_id": thread, "message":
                   f"Tạo yêu cầu nâng hạn mức {amount:,} VND cho {account}, lý do: mở rộng kênh bán lẻ quý tới".replace(",", ".")})[1]
    print(f"status={pending['status']} interrupt={json.dumps(pending.get('interrupt'), ensure_ascii=False)}")
    print(f"ERP erp.credit_requests của {account}: {before} dòng trước, {erp_rows(account)} dòng sau đề xuất (chưa ghi)")
    if pending["status"] != "approval_required":
        raise SystemExit("Agent không đưa yêu cầu vào chờ duyệt; xem câu trả lời ở trên.")

    step("5. Viewer thử duyệt (phải 403), analyst duyệt")
    print("viewer /chat/resume:", http(API, "/chat/resume", login("viewer"), {"thread_id": thread, "approve": True},
                                     allowed=(403,))[0])
    done = http(API, "/chat/resume", analyst, {"thread_id": thread, "approve": True})[1]
    print(done["answer"])
    row = sql(f"SELECT id, requested_vnd, status FROM erp.credit_requests WHERE account_id='{account}' "
              "ORDER BY updated_at DESC LIMIT 1;")
    print(f"ERP: {before} -> {erp_rows(account)} dòng; dòng mới: {row}")

    session = f"analyst:{thread}"
    step("6. Trace cùng thread")
    print(f"Langfuse (đăng nhập admin@lab.local): http://127.0.0.1:28109/project/day28/sessions/{quote(session, safe='')}")
    print("Grafana: http://127.0.0.1:28105/d/day28")

    if opts.restore:
        sql(f"UPDATE crm.accounts SET credit_vnd={old_credit}, updated_at='{old_updated}' WHERE id='{account}';")
        print(f"\nĐã trả hạn mức {account} về {old_credit:,} (Gold sẽ công bố lại sau ~1 phút).")


if __name__ == "__main__":
    main()
