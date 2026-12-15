<!-- Bản nháp của Tào Quang Vinh cho submission/REPORT.md (Đức Minh tổng hợp). Chỗ ghi [CHƯA CÓ] hoặc ___ là số liệu
     chưa đo được: điền sau CP7, KHÔNG suy đoán. Nguồn của từng câu ghi trong ngoặc vuông. -->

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
