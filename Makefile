PYTHON := $(shell command -v python3.11 || command -v python3)
export PYTHONDONTWRITEBYTECODE := 1
.PHONY: up models init data status stop verify verify-cp1 verify-cp2 verify-cp3 verify-cp4 verify-cp5 verify-cp6 verify-variants obs test-data test test-3x demo
up: init models data
	$(PYTHON) scripts/lab.py up
models:
	$(PYTHON) scripts/models.py
init:
	$(PYTHON) scripts/init_env.py
data:
	$(PYTHON) scripts/generate.py
status:
	docker compose ps -a
stop:
	docker compose stop
verify verify-cp1 verify-cp2:
	$(PYTHON) scripts/lab.py $@
verify-cp3:
	$(PYTHON) scripts/check_data.py --run
	$(PYTHON) scripts/check_data_handoff.py
test-data:
	$(PYTHON) scripts/check_data_units.py
verify-cp4:
	$(PYTHON) scripts/check_tools.py
verify-cp5:
	$(PYTHON) scripts/check_agent.py
# Biến thể của 10 case (diễn đạt khác, sửa CRM rồi hỏi lại, tài liệu độc mới...). Sửa dữ liệu nguồn rồi khôi phục.
verify-variants:
	$(PYTHON) scripts/check_variants.py
obs:
	docker compose --profile observability up -d --wait --wait-timeout 300 clickhouse redis langfuse-worker langfuse-web prometheus grafana
verify-cp6:
	$(PYTHON) scripts/check_obs.py
# Unit test chạy trong image services (host chỉ có thư viện chuẩn), rồi bộ test chấp nhận chạy từ host.
test: test-data
	$(MAKE) verify verify-cp3 verify-cp4 verify-cp5
# Ba lần liên tiếp; mỗi lần một file evidence có ID lần chạy và thời điểm. Dừng ở lần rớt đầu tiên.
test-3x: SHELL := /bin/bash
test-3x:
	for i in 1 2 3; do { echo "run $$i id $$(date +%s) at $$(date -u +%FT%TZ)"; $(MAKE) test; } 2>&1 | tee evidence/make-test-run$$i.txt; test $${PIPESTATUS[0]} -eq 0 || exit 1; done
# Demo end-to-end theo một khách (rubric F). Sửa dữ liệu lab; thêm ARGS=--restore để trả hạn mức về cũ.
demo:
	$(PYTHON) scripts/demo.py $(ARGS)
