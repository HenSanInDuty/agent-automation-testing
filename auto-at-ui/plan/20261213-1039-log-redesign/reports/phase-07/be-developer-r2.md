STATUS: DONE

# Phase 7 — be-developer vòng 2 (sửa P7-12a, P7-12b)

CONTEXT_CHECK
- conventions: docs/code-standards.md (hgraph brief liệt kê; không đọc lại toàn bộ, chỉ sửa test/script theo pattern sẵn có). AGENTS.md có quy tắc chạy `uv run ruff check .` và `uv run pytest`.
- graphs: "không graph nào phủ vùng này" (brief: 3 file mục tiêu đều chưa thuộc graph nào; không graph nào liệt kê chúng)
- blast radius: 0 file phụ thuộc vào 3 file đã sửa (hgraph brief mục 4); 3 file nền (config.py, session.py, live_qa_log_redesign_p4.py) chỉ là phụ thuộc đi ra, không đổi.

Nguồn đối chiếu: plan/20261213-1039-log-redesign/phase-02-worker-evidence.md (dòng 15, 72, 73: run pass với policy vắng `*_on_success` → không có trace, video; có ảnh chụp, runner-log, manifest), workers/playwright/src/execute.ts:228-230 và 564 (`trace_on_success ?? false`), 503-504 và 556 (`video_on_success ?? false`), packages/contracts/src/auto_at/contracts/execution.py:53-62 (`trace_on_success`, `video_on_success` mặc định False).

## P7-12a — tests/test_playwright_worker_compose.py (đã sửa)

Nguyên nhân: test `test_compose_worker_reports_a_deterministic_pass` gửi `artifact_policy` chỉ có `*_on_failure` và `retain_days`, không có `*_on_success`. Theo phase 2, worker mặc định không giữ trace và video khi pass. Kỳ vọng cũ vẫn đòi `trace` và `video` nên hỏng.

Thay đổi: bỏ `"trace"` và `"video"` khỏi tập kỳ vọng của test pass (dòng 197-208). Giữ nguyên các kind còn lại (accessibility, artifact-manifest, console-errors, dom-fragment, network-failures, page-url, runner-log, screenshot, step-history). Test hỏng (`test_compose_worker_reports_failure_and_evidence`) không đổi: vẫn đòi screenshot, trace, video.

## P7-12b — ruff (đã sửa 6 lỗi mới, không đổi hành vi)

- `plan/20261213-1039-log-redesign/qa/phase-06/s3ro-readonly-probe.py`
  - E501 dòng 1: docstring tách thành hai dòng (nội dung giữ nguyên).
  - E401 + I001 + F401: tách `import os, sys` thành `import os`, bỏ `sys` (không dùng); sắp lại block import theo isort.
  - E501 dòng 41: tách dòng print thành biến `status` rồi print (cùng giá trị `HTTPStatusCode`, cùng output).
- `tests/live_qa_log_redesign_p5.py`
  - I001: đổi thứ tự `import httpx` lên trước `import live_qa_log_redesign_p4 as p4` (giữ `# noqa: E402`). Chỉ đổi thứ tự hai import bên thứ ba; `live_qa_log_redesign_p4` vẫn được import sau `sys.path.insert`.

Lỗi sẵn `benchmark/vision/accuracy/run.py:292` (E501) để nguyên theo mốc base-ruff.txt.

Không sửa code sản phẩm (không đụng workers/, packages/, apps/). Không commit, push, checkout, stash, reset.

## Output thật

`uv run ruff check .` (exit 1, chỉ còn lỗi sẵn; lưu tại reports/phase-07/be-developer-r2-ruff.txt):
```
E501 Line too long (104 > 100)
   --> benchmark\vision\accuracy\run.py:292:101
    ...
Found 1 error.
```

`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_playwright_worker_compose.py --basetemp=.pytest-artifacts/p7-fix -p no:cacheprovider` (exit 0; lưu tại reports/phase-07/be-developer-r2-pytest.txt):
```
collected 3 items

tests\test_playwright_worker_compose.py ...                              [100%]

============================= 3 passed in 11.81s ==============================
```

`hgraph check` (exit 0):
```
hgraph check — 10 graph, 748 file source
✔ Không có vấn đề.
```

`hgraph check --changed` (exit 1; lưu tại reports/phase-07/be-developer-r2-hgraph-changed-full.txt): báo uncovered-changed cho 3 file đã sửa/thêm (tests/test_playwright_worker_compose.py, qa/phase-06/s3ro-readonly-probe.py, tests/live_qa_log_redesign_p5.py) và các file dirty khác của cây làm việc; không có drift hay stale. Đây là trạng thái đã có trước khi sửa (brief ghi cả 3 file "chưa thuộc graph nào"). Không tạo file mới nên không chạy `hgraph add`. QA r1 cũng ghi `--changed` exit 1 là false positive của cây bẩn chưa commit.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import (sửa nội dung test và script, 3 file không thuộc graph nào trước đó).
- file mới đã đưa vào graph: không có (file untracked `qa/phase-06/s3ro-readonly-probe.py` và `tests/live_qa_log_redesign_p5.py` do QA tạo trước; nếu muốn đưa vào graph, chạy `hgraph add <slug> ...` là việc của phiên chính, không tự làm ở đây)
- hgraph check --changed: exit 1 (uncovered-changed, xem trên; output lưu tại reports/phase-07/be-developer-r2-hgraph-changed-full.txt)

Ghi chú: pytest tạo thư mục `.pytest-artifacts/p7-fix` trong repo (basetemp theo lệnh được giao). Test compose gọi API của stack local đang chạy, như prompt đã cho phép. Không có tiến trình nào do tôi mở; không có gì cần dọn.
