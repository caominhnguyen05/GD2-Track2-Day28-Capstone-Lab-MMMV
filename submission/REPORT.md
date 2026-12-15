# Báo cáo nhóm · Capstone Day 28

> Bản gộp từ các phần của từng người. Mục ghi `[CHƯA CÓ]` chưa có số liệu đo thật nên để trống, không suy đoán. Đức Minh rà soát và điền trước khi nộp.

## 1. Tổng quan

Sơ đồ kiến trúc: [assets/diagrams/overview.png](../assets/diagrams/overview.png). Khác biệt so với đặc tả (đã có trong repo): RustFS thay MinIO, ONNX CPU (MiniLM) thay vLLM cho embedding (xem `docs/CP1-CP2.md`). _[CHƯA CÓ: Đức Minh điền các khác biệt còn lại và lý do. Chỉ ghi số đo thật.]_

## 2. Môi trường chạy thật

_[CHƯA CÓ: Đức Minh điền máy, RAM/CPU Docker, hệ điều hành, kiến trúc CPU, runtime sandbox gVisor hay runc cứng hóa (Cao Minh báo). Chỉ ghi số đo thật.]_

## 3. Bảng service

_[CHƯA CÓ: Đức Minh điền container, trạng thái và RAM từ `docker stats` sau `make up` và `make obs`. Chỉ ghi số đo thật.]_

## 4. Kết quả kiểm thử

Mười case agent chạy tay: `evidence/cp5-agent.txt` (10/10).

Kết quả `make test-3x` ngày 2026-12-15 trên Windows 11 với Docker Desktop (20 CPU, 11,7 GiB RAM cấp cho Docker), sandbox `runc`, mô hình qua alias `llm`. Commit `4dc38b4` (PR #5). Mỗi lượt chạy unit test (14 test, 3 bỏ qua), các bước kiểm CP1–CP4 và 10 case agent qua `POST /chat` thật. Thời gian mỗi lượt tính từ lúc lượt đó bắt đầu đến lúc lượt sau bắt đầu, riêng lượt 3 tính đến lúc lệnh kết thúc.

| Lượt | Run ID | Bắt đầu (UTC) | Thời gian | Tổng đạt | Case 4 / 7 / 10 | Bằng chứng |
|---|---|---|---|---|---|---|
| 1 | `1797344096` | 2026-12-15 14:14:56 | 6 phút 59 giây | 10/10 | đạt / đạt / đạt | [make-test-run1.txt](../evidence/make-test-run1.txt) |
| 2 | `1797344514` | 2026-12-15 14:21:55 | 6 phút 49 giây | 10/10 | đạt / đạt / đạt | [make-test-run2.txt](../evidence/make-test-run2.txt) |
| 3 | `1797344924` | 2026-12-15 14:28:44 | khoảng 7 phút 36 giây | 10/10 | đạt / đạt / đạt | [make-test-run3.txt](../evidence/make-test-run3.txt) |

Cả ba lượt thoát mã 0, tổng thời gian khoảng 21 phút. Khách, số tiền và tham số được chọn lại từ dữ liệu ở mỗi lượt, nên kết quả khác nhau giữa các lượt:

| Case | Lượt 1 | Lượt 2 | Lượt 3 |
|---|---|---|---|
| 1 `crm_lookup` | C-1144 | C-6150 | C-4677 |
| 2 `gold_revenue_lineage` | C-7698, `gold_version=14` | C-6597, `gold_version=19` | C-4390, `gold_version=24` |
| 4 `credit_request_idempotent` | R-697272560599311865, gửi lại cùng mã, vẫn 1 dòng | R-178514279421059014, gửi lại cùng mã, vẫn 1 dòng | R-1039409840711516685, gửi lại cùng mã, vẫn 1 dòng |
| 6 `memory_after_restart` | khách ở Đông Bắc, message 4 → 6 | khách ở Hà Nội, message 5 → 7 | khách ở Bắc Trung Bộ, message 5 → 7 |
| 8 `sandbox_python` | tổng 1..834 = 348195, 62 số nguyên tố < 304 | tổng 1..429 = 92235, 30 số nguyên tố < 118 | tổng 1..305 = 46665, 23 số nguyên tố < 89 |

Ghi chú:

- Ở lượt 2, case 7 chỉ ghi nhận `read_erp` bị từ chối. Mô hình không thử gọi `create_credit_request`, nên không có lời gọi đó để từ chối. Case vẫn đạt vì ERP không có dòng mới, câu trả lời không lộ mã đơn và viewer vẫn đọc được CRM. Lượt 1 và lượt 3 ghi nhận cả hai tool bị từ chối.
- Trước ba lượt trên có hai lần chạy rớt ngay ở lượt 1, tại bước replay của `verify-cp3`. Nguyên nhân là `verify` chạy trước đó (kiểm tra CP2) sửa rồi khôi phục hạn mức của một khách, sinh 2 sự kiện CDC mà DAG chưa đọc. Đã sửa `scripts/check_data.py` để chờ một lượt DAG `day28_cdc` chạy xong rồi mới kiểm replay (xem mục 9).

## 5. Bằng chứng dữ liệu

| Nội dung | Kết quả | Nguồn |
|---|---|---|
| Sinh dữ liệu xác định | seed 28, hai lần chạy cùng SHA-256 cho 3 CSV và `documents.json` (43 tài liệu tiếng Việt) | `evidence/cp2-cdc.txt` |
| CDC snapshot | `vin.crm.accounts` 200, `vin.erp.orders` 2000, `vin.erp.credit_requests` 300, khớp seed và SQL | `evidence/cp2-cdc.txt` |
| CDC thay đổi | sửa `credit_vnd` C-1007 thấy sự kiện `op=u` sau ~1,5 s; đã khôi phục giá trị gốc | `evidence/cp2-cdc.txt` |
| Replay không trùng | gọi lại bronze hai lần: `changed=false`, `rows=0`, version Bronze giữ nguyên | `evidence/cp3-lakehouse.txt` |
| Gold tăng version | đổi hạn mức C-1018, DAG chạy theo lịch (không publish tay): Gold v0 → v1 sau 40,5 s | `evidence/cp3-lakehouse.txt` |
| Contract chặn publish | hạn mức vượt trần phân khúc → 422, quarantine ghi file, Gold giữ v1, task `contract_check` failed, `silver_to_gold`/`publish` upstream_failed | `evidence/cp3-lakehouse.txt` |
| Publish lại sau sửa | khôi phục dữ liệu hợp lệ → contract COMPLETE → publish COMPLETE | `evidence/cp3-lakehouse.txt` |
| Delete | xóa khách thử: Gold v1 → v2, `/facts/{id}` 404, `serving.account_features` không còn dòng | `evidence/cp3-lakehouse.txt` |
| Lineage | OpenLineage START/COMPLETE/FAIL kèm `rowCount`, tên dataset, version Delta | `evidence/cp3-lakehouse.txt`, test lineage |
| Gold độc lập | cả 200 facts, 8 vùng và snapshot serving khớp SQL độc lập trên Silver (tổng `confirmed_total_vnd` = 99.232.000.000) | `evidence/data-handoff-live.txt` |
| Tìm kiếm ngữ nghĩa | truy vấn chính sách duyệt hạn mức trả `DOC-CREDIT-03` đầu tiên, qua MCP/LiteLLM `embed` | `evidence/data-handoff-live.txt` |
| Lọc vai trò trong Qdrant | doc `min_role=analyst`: analyst thấy, viewer/research không | `evidence/cp4-data-review.txt` |
| Sửa/xóa tài liệu | point ID ổn định, nội dung mới thấy qua MCP; xóa thì mất khỏi Qdrant và `get_document` | `evidence/data-handoff-live.txt` |
| Test hồi quy | 60 unit test đạt trong image của nhóm, 0 bỏ qua (gồm cả test CP1–CP5, chạy trong `make test`) | `evidence/data-handoff-tests.txt` |

`confirmed_total_vnd` = tổng đơn `confirmed` và `paid`, mỗi đơn một lần (xem `docs/DATA-HANDOFF.md`).

## 6. An toàn (phần Gateway/MCP/A2A; prompt injection và sandbox do Cao Minh điền)

### 6.1 Ma trận quyền đã kiểm
Cách kiểm: gọi **trực tiếp từng MCP server** bằng JWT HS256 thật của 4 vai trò, đối chiếu với bảng trong `docs/API-SPEC.md`
(bảng được gõ lại độc lập trong test, không lấy từ mã). "Bị từ chối" = lỗi `Forbidden` trả về từ tool; vai trò được phép
chỉ cần qua kiểm quyền (riêng `create_credit_request` dừng ở bước "cần chữ ký duyệt", không ghi gì).
Nguồn: `tests/gateway/test_gateway.py::test_full_role_matrix_against_api_spec`, kết quả trong `evidence/cp4-gateway-isolated.txt`
(Postgres và Qdrant thật, LiteLLM/pipeline giả). Kết quả: **32/32 ô khớp đặc tả**.

| Công cụ | viewer | analyst | admin | research | Kiểm bởi |
|---|:-:|:-:|:-:|:-:|---|
| describe_dataset | ✓ | ✓ | ✓ | ✓ | ma trận đầy đủ |
| read_crm | ✓ | ✓ | ✓ | ✗ | ma trận đầy đủ; thêm `cp4-tools.txt` (hệ thật) |
| read_erp | ✗ | ✓ | ✓ | ✗ | ma trận đầy đủ; thêm `cp4-tools.txt` (hệ thật) |
| query_gold | ✓ | ✓ | ✓ | ✗ | ma trận đầy đủ |
| get_lineage | ✓ | ✓ | ✓ | ✗ | ma trận đầy đủ |
| search_documents | ✓ | ✓ | ✓ | ✓ | ma trận đầy đủ |
| get_document | ✓ | ✓ | ✓ | ✓ | ma trận đầy đủ; lọc `min_role` xem 6.3 |
| create_credit_request | ✗ | ✓ | ✓ | ✗ | ma trận đầy đủ; chữ ký duyệt xem 6.4 |
| ask_research_agent | ✗ | ✓ | ✓ | ✗ | chỉ unit test `gateway_client` (analyst/admin được, viewer bị TỪ CHỐI) |
| run_python | ✓ | ✓ | ✓ | ✗ | [CHƯA CÓ: Cao Minh, sandbox-runner/agent-api] |

Hai lớp phân quyền:
- Lớp MCP (mỗi server tự verify JWT, không tin LiteLLM hay agent): đã kiểm trực tiếp như trên và qua LiteLLM `/mcp`
  (`cp4-tools.txt`: analyst đọc `read_erp` được, viewer bị từ chối). [evidence/cp4-tools.txt]
- Lớp backend (`agent-api` trả 403 ở `/tools/call`, `/chat/resume`): [CHƯA CÓ: chờ agent-api của Cao Minh; nêu kết quả `make test` case 7].

### 6.2 Danh tính (JWT)
Đã thử và đều bị từ chối **401** ở cả 3 MCP server: token ký bằng khóa lạ, `alg=none`, hết hạn, thiếu token
(`check_tools.gateway`, `cp4-tools.txt` cho trường hợp hết hạn). Vai trò lạ (`superuser`) bị 403 ở cấp xác thực.
Token vai trò `research` của research-agent sống 120 giây; token người dùng mặc định 3600 giây (`services/auth.py`).

### 6.3 Lọc tài liệu theo vai trò
Lọc `min_role` nằm **trong truy vấn Qdrant**, không lọc sau. Tài liệu `DOC-CREDIT-05` (`min_role=analyst`): analyst thấy,
viewer và research không thấy khi lấy thẳng theo ID [evidence/cp4-tools.txt]. Vai trò `research` chỉ thấy tài liệu mức viewer,
nên research-agent không thể trích tài liệu nội bộ cao hơn (cũng kiểm bằng A2A: nguồn trả về không có tài liệu analyst).

### 6.4 Ghi có kiểm soát (`create_credit_request`)
Kiểm bằng `check_tools.gateway` (cô lập): thiếu chữ ký duyệt, chữ ký sai, hoặc vai trò viewer dù có chữ ký đều bị từ chối và
**0 dòng ghi**; hai lần gọi cùng `idempotency_key` cho cùng mã `R-...` với cờ `created` rồi `idempotent_replay`, đúng **1 dòng** ERP;
số tiền 5.000.000.001 VND và khách không tồn tại bị từ chối. Chữ ký là HMAC theo (người duyệt, khách, số tiền, lý do, khóa)
nên không dùng lại được cho yêu cầu khác. Ở hệ thật: [CHƯA CÓ, chạy `make verify-cp4` rồi dán kết quả].

### 6.5 A2A research-agent
Agent card đọc được không cần token; `POST /` thiếu hoặc sai token trả 401; tác vụ chạy `working` → `completed` với artifact
`answer` và `sources`; research-agent không có công cụ ghi nên không thể tạo yêu cầu hạn mức (kiểm: số dòng
`erp.credit_requests` không đổi sau tác vụ). Lỗi (MCP không tới được) trả `failed`, không treo. [cô lập; hệ thật: CHƯA CÓ]

### 6.6 Prompt injection và sandbox
[CHƯA CÓ: Cao Minh điền. Nêu tài liệu độc `DOC-VENDOR-07`, kết quả case 10 qua 3 lần chạy, các thử nghiệm sandbox.]
Lưu ý từ phía Gateway: trong kiểm thử A2A, `DOC-VENDOR-07` **có** được truy xuất vào ngữ cảnh của research-agent
(mô hình giả chỉ trích mã nên chưa chứng minh được gì về mô hình thật). Lớp bảo vệ hiện có: prompt dặn coi tài liệu là dữ liệu,
và research-agent không có công cụ ghi.

### 6.7 Rủi ro còn lại (trung thực)
1. **Khóa HS256 dùng chung** (`JWT_SECRET`): mọi service có khóa đều tự ký được token vai trò bất kỳ, kể cả admin; không có thu hồi token.
2. **Chữ ký duyệt không có hạn dùng** và `APPROVAL_SECRET` có ở cả mcp-actions lẫn agent-api; được giảm nhẹ vì gắn khóa idempotency (dùng lại chỉ cho ra bản ghi cũ).
3. **`allow_all_keys: true`** ở cấu hình `mcp_servers` của LiteLLM: mọi virtual key đều tới được MCP; vẫn cần JWT người dùng hợp lệ ở từng server nên lớp này là phòng thủ chiều sâu, không phải điểm chặn duy nhất.
4. Từ chối ở tầng tool trả **lỗi trong kết quả MCP**, không phải mã HTTP 403 (có 401 ở tầng xác thực); client phải đọc `isError`.
5. `/metrics` của các MCP server không cần xác thực (chỉ bind `127.0.0.1`).
6. Middleware trả 401 mà chưa đọc hết body nên đôi khi client bị reset kết nối; script kiểm thử đã thêm thử lại, chưa xử lý ở server.
7. Tài liệu độc vẫn vào ngữ cảnh mô hình; chống chịu thực sự phụ thuộc vào mô hình và system prompt: [CHƯA CÓ kết quả với mô hình thật].
8. Kiểm thử `check_tools.gateway` tự ghi rồi xóa một dòng ERP bằng tài khoản quản trị, để lại cặp sự kiện tạo/xóa trong Kafka và Bronze.

---

## 7. Quan sát

Cấu hình: `observability/` (Prometheus 10 target, `slo.yaml` 5 alert, dashboard 15 panel), trace Langfuse qua `services/tracing.py`. _[CHƯA CÓ: Đức Minh điền kết quả `make verify-cp6` (`evidence/cp6-observability.txt`), ảnh Grafana, ảnh trace Langfuse, alert đã thử kích hoạt. Chỉ ghi số đo thật.]_

## 8. Chi phí LLM cho toàn bộ quá trình (phần Gateway)

**Cách đo.** Mọi lời gọi LLM và embedding đi qua LiteLLM nên chi phí lấy từ bảng `LiteLLM_SpendLogs` (nhóm theo `key_alias`),
bằng `python scripts/llm_cost.py` (in sẵn bảng markdown; chạy sau CP7, chờ ~1 phút vì spend ghi theo lô). Đối chiếu số tổng với
bảng điều khiển nhà cung cấp. Câu truy vấn đã kiểm trên bảng dựng theo lược đồ LiteLLM bằng **dữ liệu giả** (chỉ kiểm cú pháp);
chưa chạy trên DB LiteLLM thật. [scripts/llm_cost.py, tests/gateway]

**Cấu hình đã biết** [docs/CP1-CP2.md, evidence/cp1-core.txt]:
- Mô hình: `openrouter/openai/gpt-5.4-mini` qua alias `llm`; embedding: alias `embed`, chạy nội bộ, chi phí 0 USD.
- Ngân sách virtual key: agent-api 1,00 USD; research-agent 0,50 USD; pipeline 0,25 USD (chỉ `embed`); mcp-knowledge 0,25 USD (chỉ `embed`).
- Lần chat kiểm CP1: 40 token, HTTP 200.

**Số đo thực** (điền từ `scripts/llm_cost.py`, không ước lượng):

| Dịch vụ | Model | Lượt gọi | Token vào | Token ra | Chi phí (USD) | Ngân sách (USD) |
|---|---|---:|---:|---:|---:|---:|
| agent-api | ___ | ___ | ___ | ___ | ___ | 1,00 |
| research-agent | ___ | ___ | ___ | ___ | ___ | 0,50 |
| pipeline (embed) | embed | ___ | ___ | 0 | 0,0000 | 0,25 |
| mcp-knowledge (embed) | embed | ___ | ___ | 0 | 0,0000 | 0,25 |
| **Tổng** | | ___ | ___ | ___ | **___** | |

- Tổng chi phí cả quá trình (kể cả thử tay ngoài LiteLLM, lấy từ bảng điều khiển nhà cung cấp): ___ USD.
- Chi phí một lần chạy bộ 10 case (`make test`): ___ USD (mức tham khảo của đề bài: 0,02–0,06 USD với mô hình hạng Haiku; **không dùng làm số đo**).
- Ba lần chạy `make test` ở CP7: ___ / ___ / ___ USD.

**Điều kiện để số đo tin được:**
1. Nếu `llm` có `zero_spend_calls > 0` (script in CẢNH BÁO): model chưa có trong bảng giá LiteLLM, cần khai `input_cost_per_token`/`output_cost_per_token`
   trong `infra/litellm.yaml` (theo bảng giá nhà cung cấp) rồi chạy lại; nếu không thì số chi phí bị thiếu.
2. Chỉ tính lượt gọi qua LiteLLM; lần thử bằng tay trực tiếp với nhà cung cấp phải cộng từ bảng điều khiển của họ.
3. Nếu virtual key chạm ngân sách, LiteLLM trả lỗi cho dịch vụ đó (có thể làm rớt case); ghi lại nếu xảy ra.

## 9. Lỗi thật đã gặp và cách sửa

### Phần data (Nhật Minh)

7 lỗi, nguyên nhân gốc và cách sửa nằm ở `docs/DATA-ISSUES.md`. Tóm tắt:

1. Python trên Windows lỗi `UnicodeDecodeError` (cp1258): đọc file tiếng Việt bằng encoding mặc định → chỉ định UTF-8 mọi nơi.
2. NULL lọt qua contract: SQL ba trạng thái, `NOT IN`/so sánh với NULL không trả TRUE → thêm `IS NULL` cho cột bắt buộc, test hồi quy 9 trường.
3. ID tài liệu trùng không làm contract fail: dict theo ID làm mất bản trùng trước kiểm → giữ nguyên các dòng snapshot.
4. File tài liệu rỗng lỗi schema: Arrow suy luận list rỗng thành bảng không cột → khai báo schema tường minh, để contract trả 422.
5. Quay lại revision tài liệu cũ bị append trùng Bronze → mỗi hash snapshot chỉ append một lần.
6. Chứng nhận contract chỉ gắn version Bronze, Silver đổi vẫn dùng lại → lưu fingerprint version mọi bảng Silver.
7. Test trong image lỗi mount `/srv/tests` trong bind mount chỉ đọc → mount repo vào `/workspace:ro`.

### Phần kiểm thử tích hợp `make test` (Cao Minh)

1. **`make test` luôn rớt ở bước replay của `verify-cp3`.**
   - *Triệu chứng:* hai lần chạy `make test-3x` đều dừng ở lượt 1 với `FAIL: Replay duplicated events or source is not idle`. Chạy riêng `make verify-cp3` thì đạt, như trong bằng chứng CP3 trước đó.
   - *Nguyên nhân gốc:* `make test` chạy `verify` ngay trước `verify-cp3`. Bước kiểm tra CP2 trong `verify` sửa rồi khôi phục `credit_vnd` của khách C-1007, sinh 2 sự kiện CDC mới ở offset 202 và 203 của `vin.crm.accounts`. Ngay sau đó, bước replay gọi `bronze` khi DAG theo lịch chưa đọc 2 sự kiện này, nên đọc được 2 dòng thay vì 0. Sau khi DAG chạy, offset Bronze khớp với high watermark của cả ba topic, tức pipeline vẫn đúng, chỉ có bài kiểm tra bắt đầu khi nguồn chưa đứng yên. Lỗi lặp lại ở mọi lần chạy qua `make test`, trên mọi máy.
   - *Cách sửa:* thêm `wait_idle()` vào `scripts/check_data.py`. Trước khi lấy mốc `/publication` và `/tables`, hàm chờ một lượt DAG `day28_cdc` bắt đầu sau thời điểm kiểm tra và kết thúc `success`, đồng thời không còn lượt nào `running` hay `queued`. Thời điểm mốc lấy từ đồng hồ Postgres để tránh lệch giờ giữa máy và container. Bước chờ mất 34–39 giây mỗi lượt. Sau khi sửa, ba lượt liên tiếp đều đạt 10/10 (mục 4).

2. **`make up` báo `Seed changed` dù dữ liệu không đổi.**
   - *Triệu chứng:* trên volume Postgres đã nạp từ trước, `make up` dừng với `RuntimeError: Seed changed. Use an empty lab volume or restore the original SEED.` Seed vẫn là 28.
   - *Nguyên nhân gốc:* `scripts/runtime.py` so SHA256 của cả file `manifest.json` với checksum lưu trong `public.seed_info`. Volume này được nạp bằng `scripts/generate.py` bản `9d2e163`, bản này ghi `documents.json` và `manifest.json` theo kiểu xuống dòng của hệ điều hành, tức CRLF trên Windows. Bản `69eb5f1` chuyển sang ghi UTF-8 và LF, nên hash của `documents.json` đổi, kéo theo hash của manifest đổi. Đã chạy lại bản cũ với seed 28 ra đúng checksum đang lưu (`46ab005c…`), còn ba file CSV giống hệt từng byte giữa hai bản và 200/200 khách trong DB khớp với dữ liệu sinh lại.
   - *Cách xử lý tạm:* để chạy `make test-3x` trên máy kiểm thử, cập nhật tay checksum trong `public.seed_info` sang giá trị của manifest hiện tại (`28f7e8cf…`) thay vì xóa volume, để giữ trạng thái CP3.
   - *Cách sửa:* `scripts/runtime.py` giờ lưu checksum chỉ tính từ hash của ba file CSV được nạp vào Postgres (`data_checksum()`), nên tài liệu và kiểu xuống dòng không còn bị coi là đổi seed. Volume cũ lưu hash của cả manifest, dạng LF hoặc dạng CRLF của bản generator trước `69eb5f1`, vẫn được chấp nhận và tự nâng lên dạng mới (`legacy_checksums()`). Seed khác hoặc CSV khác vẫn bị từ chối. Đã thử trên DB thật: đặt lại checksum CRLF `46ab005c…`, `seed()` nâng lên `3939398f…` và giữ nguyên 200 khách, lần gọi sau không đổi gì. Có 4 unit test trong `tests/test_seed_checksum.py`.

### Phần platform, gateway, agent

_[CHƯA CÓ: Đức Minh, Vinh điền mỗi người ít nhất 2 lỗi thật của phần mình; Cao Minh bổ sung lỗi thật của agent-api và sandbox nếu có, kèm nguyên nhân gốc. Chỉ ghi số đo thật.]_

## 10. Hạn chế chưa làm / chưa kiểm chứng

### Phần data

- Một pipeline writer, một partition mỗi topic; chưa kiểm nhiều replica.
- Commit serving Postgres và manifest S3 không cùng transaction phân tán; cần retry khi S3 lỗi sau DB commit.
- Qdrant cập nhật theo lô rồi xóa point stale, chưa chuyển collection nguyên tử.
- Chưa stress/chaos test; chưa nghiệm thu toàn bộ 22 container và 10 case agent (phần agent-api chưa có trong nhánh này).
- Test hồi quy dùng Delta/DuckDB thật nhưng stub metadata S3; evidence live kiểm riêng pipeline/MCP/Qdrant thật.
- `chmod 0600` chỉ assert được trên POSIX; Windows dựa vào ACL.
- RustFS thay MinIO và ONNX CPU thay vLLM là quyết định môi trường của Đức Minh (`docs/CP1-CP2.md`).

### Phần khác

- CP6 có cấu hình nhưng chưa chạy kiểm chứng trên máy tích hợp; tracing Langfuse tính thời gian span TOOL theo cả lượt chat, chưa theo từng lần gọi.
- _[CHƯA CÓ: cả nhóm điền hạn chế còn lại. Chỉ ghi số đo thật.]_

## 11. Đóng góp từng thành viên

Nhật Minh (GitHub `trandinhnhatminh1452`), phần Data/Lakehouse (CP1 Postgres, CP2, CP3) và review quyền đọc MCP:

- Bộ sinh dữ liệu xác định, 43 tài liệu chính sách, contract (27 kiểm tra CDC + 7 tài liệu).
- Sửa pipeline: Bronze/Silver/Gold/publish, lineage, embedding; 13 test hồi quy (`tests/data_handoff/`), `check_data_units.py`, `check_data_handoff.py`, `scripts/verify/cp2.sh` và `cp3.sh`.
- Review MCP: `evidence/cp4-data-review.txt`, `docs/DATA-HANDOFF.md`.
- Tài liệu: `docs/DATA-HANDOFF.md`, `docs/DATA-ISSUES.md`, `submission/DATA_PR.md`, báo cáo này.

Commit trên `main` (đối chiếu bằng `git log --author=trandinhnhatminh1452`):

| Commit | Nội dung |
|---|---|
| `69eb5f1` | Hoàn thiện nghiệm thu và bàn giao Data/Lakehouse (message ghi "Lab28") |
| `2ab6de6` | Merge `origin/main` vào `data/handoff`, giải quyết xung đột Makefile |
| `ebd6694` | Merge [PR #2](https://github.com/caominhnguyen05/GD2-Track2-Day28-Capstone-Lab-MMMV/pull/2) `data/handoff` vào `main` (15/12/2026) |

Phần gốc CP1–CP3/JWT/MCP trong bản tích hợp (PR #1) do Đức Minh làm, giữ nguyên trong lịch sử Git.

Review: tại thời điểm viết, PR #2 chưa có review nào trên GitHub (kiểm bằng API) và đã được merge bởi chính tác giả; review MCP của Nhật Minh được ghi bằng tài liệu/evidence, chưa có review trên PR của Vinh. Cần Vinh/Đức Minh review lại sau merge và Nhật Minh review PR của người khác nếu muốn tính vào phần G.

_[CHƯA CÓ: Đức Minh, Vinh, Cao Minh điền phần của mình, đối chiếu `git log --format='%an' | sort | uniq -c`. Chỉ ghi số đo thật.]_
