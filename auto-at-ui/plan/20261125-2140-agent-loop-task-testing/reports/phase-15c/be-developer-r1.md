STATUS: ESCALATE

# Phase 15c — sửa lỗi e2e phase 16 (be-developer, r1)

CONTEXT_CHECK
- conventions: `docs/code-standards.md`, `AGENTS.md` (repo không có `docs/api-conventions.md`)
- graphs: `agent-task-draft`, `playwright-vision-worker` (đọc qua `hgraph brief`; không đổi import nên không `sync`)
- blast radius: `hgraph brief` cho `routes/runs.py`, `agent_task_renderer.py`, `contract.ts`: 13 file bị phụ thuộc (`agent_task_draft.py`, `execute.ts`, `contract.spec.ts`, `server.ts`, các test phase 08-15b), 13 file nền

## Kết luận
- F1, F3, ca (i): xong. F2: **ESCALATE** (renderer không đủ dữ liệu; cần sửa ở nơi sinh `verified_text`, ngoài phạm vi 15c). Không chạy model thật, không rebuild stack.

## Impact inventory
Database: không đụng. Contract chung (`packages/contracts`, `vision-contract.generated.ts`): không đổi, không regenerate. Public contract đụng: worker `validatePlaywrightTestSourceMode` nhận thêm khoá `traceparent` tuỳ chọn.

## F1 — chọn sửa phía worker
Lý do (ladder): `traceparent` trong `runner_config` là chủ ý của control plane (`runs.py:268`, test `tests/test_run_routes.py:112` ghim) và worker đã đọc nó để gắn log (`observability.ts:29` `traceContext(record.traceparent ?? config.traceparent)`). Bỏ ở route sẽ mất tương quan log của mọi run; sửa worker là 1 chỗ, không đổi contract Python. Không làm yếu kiểm khoá: chỉ `traceparent` được miễn, phải khớp `^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$`, khoá lạ khác vẫn bị từ chối; hàm trả về config đã bỏ `traceparent` (hình dạng như cũ).
- `workers/playwright/src/contract.ts`: thêm hằng `TRACEPARENT`, tách `traceparent` trước `hasExactKeys`.
- `workers/playwright/src/contract.spec.ts`: 2 test mới (chấp nhận traceparent hợp lệ kể cả qua `preflightPlaywrightTestSource`; vẫn từ chối traceparent sai/số/khoá lạ `shell`).
- Route `runs.py`: không đổi (test route hiện có đã ghim traceparent trong outbox).

Chứng minh fail trên code cũ / pass trên code mới (`npx.cmd playwright test src/contract.spec.ts`):
```
== OLD (contract.ts của HEAD)
  1) src\contract.spec.ts:72:1 › accepts the traceparent POST /runs stamps on a generated-source run (phase 15c F1)
    Error: invalid playwright_test_source runner configuration   at src\contract.ts:94
  1 failed, 15 passed
== NEW
  ok 8 ... accepts the traceparent POST /runs stamps ...   ok 9 ... still rejects a malformed traceparent or any other unknown key
  16 passed, 1 skipped
```
(test thứ 2 pass trên cả hai vì nhánh từ chối vốn đã có; ca fail-trên-cũ là test thứ nhất.) Worker image trên stack phải build lại trước phase 16 r2.

## F2 — ESCALATE
Renderer (`agent_task_renderer.py:61-72`) chỉ nhận `trace.task_assessment.verified_text.items` = `{kind, text, check_index}`; gói vết không có thông tin quan sát nào (không có quan sát theo bước, không có nhãn trước/sau), thứ tự item theo `check_index`/thứ tự trích dẫn, không theo thời gian. Không có cách đúng để renderer biết chữ nào thấy sau thao tác cuối mà không đổi contract. Đoán bằng nội dung check (model tự viết) là không chấp nhận được. Không sửa renderer.

```
ESCALATE
- vì sao: cần dữ liệu "thấy sau thao tác cuối" mà AgentTaskTrace không có; renderer không thể tự suy
- đề xuất (không đổi contract AgentTaskTrace / trace_hash / schema verified_text): sửa nơi sinh ứng viên.
  `apps/control-plane/application/vision_agent_loop.py:661,675,731`: `seen = ObservedText()` cộng dồn MỌI quan sát của phiên
  (`seen.add(bound.observation)` mỗi vòng), rồi `verify_quotes(output.checks, seen)`. Đổi thành verify theo quan sát CUỐI
  (quan sát ngay trước khi model kết luận, tức sau thao tác cuối): mỗi vòng `last = ObservedText(); last.add(bound.observation)`,
  truyền `last` vào `verify_quotes` (có thể giữ `seen` cộng dồn cho cờ `truncated`). Phiên mới sẽ chỉ có ứng viên thấy ở trạng
  thái cuối ("3 việc, 1 đã xong" chứ không phải "2 việc, 1 đã xong"); renderer không đổi. Phiên cũ đã lưu giữ ứng viên cũ.
  Rủi ro: ứng viên giảm ở task khác (đúng ý), `search-results` (F4, 0 ứng viên) không đổi. Cần test ở `tests/test_vision_verified_text.py`
  / `test_vision_agent_loop*.py` (ứng viên chỉ thấy ở quan sát trước bị loại). File này thuộc phase 10/phase 05 loop, ngoài "File liên quan" của 15c.
- cần quyết định: cho phép mở rộng phạm vi 15c sang `vision_agent_loop.py` (+ test) hay lập phase riêng
- bằng chứng: be-developer-r1 phase 16 F2; mã dẫn ở trên
```
Hệ quả: tiêu chí xong 1 (phần F2) và phase 16 r2 cho `todo-add` chưa chạy được cho tới khi F2 được sửa.

## F3 — danh sách nơi lưu
- `docs/adr/047-assessment-to-playwright-draft.md`: nơi 9 thêm đoạn "Bổ sung phase 15c" (`0-trace.network` `postData`, `resources/<sha1>.dat` khi trang gửi request; spike 07 dùng trang `data:`; vẫn nơi 9, không loại artifact mới; `0-trace.stacks` vẫn 0); đoạn Q11 thêm điều kiện sử dụng (giá trị chỉ nhập ở request tạo draft; nếu câu task chứa giá trị thì model chép vào `task_assessment`, `visual_agent_steps.memory/evaluation_previous_goal/next_goal`, ngoài danh sách, không có code che); mục Rủi ro thêm "Giá trị nằm trong câu task".
- `scripts/run_agent_task_draft_e2e.py`: `ARTIFACT_PLACES_EXPECTED` thêm `0-trace.network` và `.dat` (bỏ loại trừ `.network` trong `artifact_verdict`); thêm `FREE_TEXT_PLACES`, `VALUE_IN_TASK_TEXT`, `clean_table_hits`, `free_text_hits` (giá trị có trong câu task: cột chữ tự do báo riêng; giá trị marker vẫn không được chạm các bảng phiên); scan dùng chúng.
- `tests/test_agent_task_draft_e2e.py`: test artifact đổi kỳ vọng (network/.dat expected, `0-trace.stacks` unexpected); test mới `test_free_text_hits_are_accepted_only_for_values_the_task_text_contains`.
- `plan/.../phase-16-end-to-end-fixture.md`: ngoài tiêu chí 3(i), sửa 1 câu ở tiêu chí 4 ("`0-trace.network`/`0-trace.stacks` không có") vì mâu thuẫn trực tiếp với script đã cập nhật; ghi để lead biết (lệch nhẹ phạm vi "chỉ tiêu chí 3(i)").

## Ca (i)
`scripts/run_agent_task_draft_e2e.py` `case_i` kỳ vọng `409 assessment_not_achieved` (ca DB `test_i_...` giữ `locator_unavailable`); `phase-16-end-to-end-fixture.md` tiêu chí 3(i) sửa tương ứng. Test e2e không ghim `locator_unavailable` cho ca thật nên không cần sửa.

## Kiểm thử (output thật)
```
$ uv run ruff check .
All checks passed!
```
Container tạm `p15c-pg` (postgres cổng 55437) + `p15c-pytest` (image `auto-at-ui-control-plane`, `uv sync --frozen --group dev` bỏ basedpyright/ruff/node wheel vì tải lỗi), `CODEX_BRIDGE_ENABLED=false`:
```
19 file (phase 08-15b, test_agent_task_draft_e2e, test_vision_verified_text, test_run_routes, test_task_stability)
2 failed, 806 passed, 3 skipped, 2 xfailed in 252.50s
FAILED tests/test_run_routes.py::test_create_run_commits_run_audit_and_outbox_atomically
FAILED tests/test_run_routes.py::test_artifact_archive_is_tenant_scoped_and_contains_verified_evidence
  -> psycopg.OperationalError: connection to 127.0.0.1:5432 refused (file này cần DB cổng 5432, container không có; môi trường, không phải hồi quy)
```
Host: `uv run pytest tests/test_run_routes.py` -> `4 passed`. Host `tests/test_agent_task_draft_e2e.py` -> `11 passed, 18 skipped` (ca DB skip vì Kiri không forward cổng; đã chạy trong container). Host renderer + qa_p11 + task_stability + benchmark: `1 failed (test_codex_bridge_benchmark: hash manifest lệch), 215 passed`; chạy `python .pytest-artifacts/refresh_manifest.py` (refresh 4 file không phải của phase này: `vision-dashboard.spec.ts`, `test_vision_tree_capacity.py`, `routes/generation.py`, `generation-dashboard.tsx`) -> `7 passed, 3 skipped`.
Worker: `npm.cmd run typecheck` (không lỗi); `npx.cmd playwright test src/contract.spec.ts src/observability.spec.ts` -> `20 passed, 1 skipped`.
Không có test F2 (ESCALATE).

## Lỗi ngoài phạm vi
- `benchmark/vision/codex/manifest.json` đã drift trước phase này ở 4 file nêu trên (đã refresh theo hướng dẫn prompt).
- F4 (`search-results` 0 ứng viên): không sửa, theo plan.

## GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi import. `workers/playwright/src/contract.ts` vốn chưa thuộc graph nào (hợp đồng thực thi chung, không phải vision worker); không nhồi vào `playwright-vision-worker`, gợi ý lập graph riêng nếu cần.
- file mới đã đưa vào graph: không có
- `hgraph check`: `8 graph, 559 file source / ✔ Không có vấn đề.`
- `hgraph check --changed`: `File vừa đổi: 72`, `✖ [uncovered-changed]` liệt kê toàn đường dẫn tiền tố `auto-at-ui/` (vd `auto-at-ui/apps/control-plane/agents/prompts/agent_loop.py`, `.../agents/shared/evidence.py`): false positive đã biết (git root ở thư mục cha).

Dọn dẹp: `docker rm -f p15c-pg p15c-pytest` đã chạy; không còn container/tiến trình nào của tôi.
