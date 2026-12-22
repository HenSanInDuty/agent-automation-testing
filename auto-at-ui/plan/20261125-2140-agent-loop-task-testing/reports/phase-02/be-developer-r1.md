STATUS: DONE

# Phase 02 — chữ trên trang: contract + worker (be-developer r1)

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (chỉ mục trỏ AGENTS.md), docs/adr/046-agent-loop-task-testing.md
- graphs: playwright-vision-worker, vision-exploration (codex_bridge.py thuộc vision-exploration; codex-bridge.md không có trong brief)
- blast radius: 21 file bị phụ thuộc / 11 file phụ thuộc (hgraph brief cho vision-dom.ts, vision-operations.ts, codex_bridge.py, vision_worker.py)

## Impact inventory
- Database: không đụng. Migration: không.
- Contract công khai đổi: `CodexDomObservation` (+3 trường tuỳ chọn), `VisualWorkerOpen.required_capabilities` (+`page-text-v1`, max_length 10 -> 11), `open` trả thêm capability. Không đụng `TestExecutionRequest/Result`, không đụng `codex-dom-v11`.
- Caller: trường mới có default, không caller Python nào đổi chữ ký. `observeDom` TS thêm option `pageText` (chỉ `vision-operations.ts` gọi).

## Tên trường / capability / trần
- Capability `page-text-v1`; trường `page_text` (`kind`: alert|status|heading|paragraph, `text`), `page_text_truncated`, `page_text_skipped`.
- Trần: 24 mục, 160 ký tự/mục (cắt, kết thúc "…"), 4096 byte UTF-8 tổng; trần 65 536 byte của observation (và `max_bytes` của request) bỏ chữ trước, không bỏ element. Hằng `PAGE_TEXT_*` ở `codex_bridge.py` và `vision-dom.ts`, giữ bằng nhau.
- Chỉ thu khi `agent_mode === true` VÀ `required_capabilities` có `page-text-v1` (`vision-operations.ts` -> `session.pageText`).

## File
Sửa:
- `packages/contracts/src/auto_at/contracts/codex_bridge.py` — `CodexPageTextItem`, 3 trường, serializer bỏ giá trị rỗng, trần byte; text đi qua `validate_locator_value` (tái dùng, không bộ lọc mới).
- `packages/contracts/src/auto_at/contracts/vision_worker.py` — capability mới.
- `workers/playwright/src/vision-contract.generated.ts` — chỉ do exporter sinh.
- `workers/playwright/src/vision-dom.ts` — `collectPageText` + nối vào `observeDom`; lọc nhạy cảm bằng `safeLocatorValue` đã có (tái dùng, không regex mới); log `vision.dom.page_text` (chỉ số đếm, không chứa chữ).
- `workers/playwright/src/vision-operations.ts` — capability trong `open`, cờ `pageText`, truyền vào `observeDom`.
- `workers/playwright/src/fixtures/agent-loop-target.ts` — 4 route fixture (`/page-text`, `-sensitive`, `-many`, `-bytes`).
- `workers/playwright/src/vision-agent-mode.spec.ts` — 4 spec mới.
- `tests/test_codex_bridge_contracts.py`, `tests/test_vision_worker_contracts.py` — test mới.
- `docs/adr/046-agent-loop-task-testing.md` — mục 9.
- `benchmark/vision/codex/manifest.json` — chỉ qua `refresh_manifest.py` (6 file refreshed).
Tạo:
- `packages/contracts/fixtures/vision-worker-v4/dom-observation.page-text.accepted.json` (fixture có chữ; TS `vision.spec.ts` chia sẻ nó và qua).
Không sửa: `vision-dom.spec.ts` (chạy như hồi quy; spec mới đặt ở agent-mode spec vì cần phiên agent + fixture agent-loop), `test_vision_dom_transport.py` (không cần đổi; qua).

Ladder: không file/dependency mới ngoài 1 fixture JSON. Tái dùng `validate_locator_value` (vision.py:227) và `safeLocatorValue` (vision-contract.ts:23), pattern `model_serializer(mode="wrap")` giống `omit_absent_agent_context` (codex_bridge.py). Chỗ đơn giản có trần ghi `ponytail:` trong vision-dom.ts.

## Bảng tiêu chí -> bằng chứng
| # | Tiêu chí | Bằng chứng | Kết quả |
|---|---|---|---|
| 1 | Không chữ => byte như cũ; hash không đổi | `test_observation_without_page_text_keeps_its_canonical_bytes_and_hash` (hash cố định `2b10cade...3d78` tính bằng contract HEAD, so khớp trước khi hardcode); `test_page_text_is_serialized_only_when_present...`; `test_codex_bridge_contracts.py`, `test_vision_dom_transport.py` qua không sửa expected cũ; `test_agent_loop_contracts/bridge` qua (codex-dom-v11 nguyên) | PASS |
| 2 | exporter + `--check` + test_vision_worker_contracts | `export_vision_worker.py` chạy, `--check` exit 0; `test_generated_worker_contracts_are_current` qua | PASS |
| 3 | capability trong `open`; chỉ thu khi agent_mode + capability | spec "page text is read..." (`opened.capabilities` chứa `page-text-v1`); spec "without the capability, or outside agent mode..." (cả hai nhánh: agent không xin capability, và xin capability nhưng không agent_mode => page_text rỗng/false/0) | PASS |
| 4 | thu alert/status/heading/đoạn; bỏ ẩn, script/style, input; cắt dài; vượt số mục => cờ | spec "page text is read, in priority order..." (display:none, hidden, aria-hidden, visibility, opacity, sr-only 1px, lệch ngoài màn hình, script/style, input/password/textarea, contenteditable, nút "Đóng"; đoạn dài bị cắt <=160 + "…"); spec "page text is capped..." (30 đoạn => 24 + truncated; 9 mục theo trần 4096 byte + truncated; `max_bytes` nhỏ hơn => bớt chữ + truncated) | PASS |
| 5 | Nhạy cảm bị lọc, kể cả `owned-test-target-v1` | spec "sensitive page text is dropped and counted, also on an owned test target" (e-mail, `password=`, "token", số 10 chữ số, URL, "Reset password" => 6 mục lọc, `page_text_skipped` = 6, chữ không xuất hiện trong JSON; chạy cả hai chế độ) ; Python: `test_page_text_rejects_sensitive_or_unbounded_text` (9 tham số) | PASS |
| 6 | typecheck + 2 spec + ruff | xem dưới | PASS |
| 7 | refresh_manifest + benchmark test | xem dưới | PASS |
| 8 | ADR-046 mục bổ sung | mục 9 (capability, trần, bộ lọc, dữ liệu tới provider, hệ quả "Reset password") | PASS |

## Output thật
```
$ uv run python packages/contracts/export_vision_worker.py --check ; echo $?
0
$ uv run ruff check .
All checks passed!
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_vision_worker_contracts.py tests/test_codex_bridge_contracts.py tests/test_vision_dom_transport.py -q --basetemp=.pytest-artifacts/tmp-p2 -p no:cacheprovider
126 passed in 0.66s
$ ... pytest tests/test_agent_loop_contracts.py tests/test_agent_loop_bridge.py -q ...
100 passed, 10 skipped in 1.80s
$ uv run python .pytest-artifacts/refresh_manifest.py
6 refreshed: codex_bridge.py, test_codex_bridge_contracts.py, vision-dom.ts, vision-operations.ts, vision-contract.generated.ts, vision_worker.py
$ ... pytest tests/test_codex_bridge_benchmark.py -q ...
7 passed, 3 skipped in 0.38s
$ cd workers/playwright && npm.cmd run typecheck
> tsc --noEmit            (không lỗi)
$ npx.cmd playwright test src/vision-dom.spec.ts src/vision-agent-mode.spec.ts
87 passed (3.2m)
$ npx.cmd playwright test src/vision.spec.ts -g shares
1 passed (2.3s)       (fixture dùng chung vision-worker-v4 gồm file mới)
```
Spec worker không đỏ vì `invalid_step_deadline`; không cần chạy lại. Không dùng stash.

## GRAPH_UPDATE
- graph đã cập nhật: không cần sync — không đổi import/kiến trúc; file mới duy nhất là fixture JSON, các fixture JSON anh em trong cùng thư mục cũng không thuộc graph nào (graph chỉ phủ source). Không lập graph mới.
- hgraph check: `✔ Không có vấn đề.` exit 0.
- hgraph check --changed: exit 1, `[uncovered-changed]` cho 9 file có tiền tố `auto-at-ui/` — lỗi giả đã biết, chứng minh bằng `hgraph which`: `vision_worker.py`, `vision-contract.generated.ts`, `vision-dom.ts`, `vision-operations.ts`, `agent-loop-target.ts`, `vision-agent-mode.spec.ts` đều thuộc `playwright-vision-worker`; `codex_bridge.py` thuộc `vision-exploration`. Hai file test Python (`tests/test_codex_bridge_contracts.py`, `tests/test_vision_worker_contracts.py`) và fixture JSON cũng báo "chưa thuộc graph" nhưng đây là tình trạng sẵn có (test Python và fixture không thuộc graph nào trước phase này).

## Ghi chú / việc cho người sau
1. Fixture "rejected" cho text nhạy cảm không thêm được: `validateVision` TS chỉ chạy kiểm tra ngữ nghĩa theo tên model ở cấp ngoài (vision-contract.ts:147 chỉ `CodexDomElement`), không đệ quy; `vision.spec.ts` yêu cầu mọi fixture rejected phải bị TS từ chối, nên fixture đó sẽ làm đỏ spec. Thêm kiểm tra `page_text` vào `vision-contract.ts` (ngoài *File liên quan*) mới làm được; tôi không mở rộng. Từ chối phía Python được test inline. Lọc phía worker vẫn có (`safeLocatorValue`) nên không lệch.
2. Quan sát TS sau `validateVision` luôn điền default => JSON worker trả về có `page_text: []`, `page_text_truncated: false`, `page_text_skipped: 0` khi không bật capability. Phía Python parse xong thì serialize bỏ các trường này (đã test). Tiêu chí 3 hiểu là "không có chữ" (rỗng/mặc định), không phải "khoá vắng mặt" ở JSON thô của worker. Byte reservation trong worker đã tính các default này.
3. `vision-dom.ts` và `vision-operations.ts` chứa byte NUL thật (join("\0")) nên grep báo "binary"; đã giữ nguyên (kiểm tra bằng `grep -P '\x00'`: vision-dom.ts 2 dòng như cũ).
4. `page_text_skipped` đếm mục bị lọc nhạy cảm để phase 04 đo (cũng log `page_text_filtered`). Mục "Reset password"/"Password" bị lọc theo chính sách hiện tại; không đổi.
5. Cắt chữ dài không đặt cờ `page_text_truncated` (cờ chỉ cho vượt số mục/byte); chữ bị cắt có dấu "…".

## Chưa làm (đúng phạm vi)
`render_snapshot`, prompt, `vision_agent_loop.py` (phase 03); phía control plane chưa yêu cầu capability nên hành vi planner v4 không đổi.
