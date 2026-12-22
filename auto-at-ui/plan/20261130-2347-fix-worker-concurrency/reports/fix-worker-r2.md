STATUS: DONE

# Gate 3 vòng 2 - bỏ gate khỏi /preflight

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (đã đọc ở r1)
- graphs: playwright-vision-worker
- blast radius: như r1 (execute.ts, server.ts, run-gate.spec.ts, README)

## Kiểm tra trước: preflight có mở browser không?
- Code: `preflightPlaywrightTestSource` chỉ `spawn node cli.js test --list` (execute.ts, nhánh preflight); `chromium.launch` duy nhất trong execute.ts nằm ở nhánh steps `web_ui` cũ của `executeRequest`, không liên quan preflight. Nhận định "preflight chromium.launch" trong Gate 1 là sai chỗ: `chromium.launch` đó là của nhánh steps cũ và `vision`.
- Đo (container 512 pids/1536m, mã hiện tại, 4 preflight đồng thời, không gate): 4/4 accepted, pids từ 37 lên peak 85, bộ nhớ peak 666 MB (gồm cả tsx harness). Không có cây Chromium.
=> KHÔNG mở browser, làm đúng đề nghị leader.

## Thay đổi
- `execute.ts`: bỏ `acquire`/`releaseSlot` và hằng `PREFLIGHT_QUEUE_WAIT_MS` khỏi preflight; comment giải thích. Gate chỉ còn cho `/execute`.
- `server.ts`: bỏ nhánh `WorkerBusyError` -> 503 và import tương ứng; `/preflight` về như cũ.
- `run-gate.spec.ts`: thay 2 test preflight chờ/busy bằng 1 test "preflight không bị gate: trả accepted khi mọi slot đang bị giữ".
- `README.md`: mục Concurrency viết lại (preflight không qua gate, không bao giờ 503).
- control-plane (`generation.py`, `runners.py`) không đụng, không cần sửa.

## Kiểm tra
- Spec trong image worker: `run-gate`, `contract`, `execute-results`, `observability` -> `43 passed (11.0s)`, 0 skipped, 0 failed.
- `npm run typecheck`: exit 0. `npm run lint`: 23 lỗi `no-explicit-any` sẵn có, không thêm.
- Container tạm `--rm` đã thoát; không rebuild/restart stack.

GRAPH_UPDATE
- graph đã cập nhật: không cần thêm - không thêm/xoá file, không đổi import (run-gate.ts, run-gate.spec.ts đã vào graph ở r1)
- file mới đã đưa vào graph: không
- hgraph check --changed: không có mục nào liên quan run-gate; các `uncovered-changed` còn lại là file checklist/control-plane đã biết và false positive tiền tố `auto-at-ui/` (như r1)
