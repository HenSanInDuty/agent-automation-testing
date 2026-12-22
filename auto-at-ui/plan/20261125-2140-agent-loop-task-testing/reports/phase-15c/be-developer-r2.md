STATUS: PASS

# Phase 15c — sửa lỗi e2e phase 16 (be-developer, r2, gồm phần r1)

CONTEXT_CHECK
- conventions: `docs/code-standards.md`, `AGENTS.md` (repo không có `docs/api-conventions.md`)
- graphs: `agent-task-draft`, `playwright-vision-worker` (đọc qua `hgraph brief`; không đổi import nên không `sync`)
- blast radius: `hgraph brief` cho `routes/runs.py`, `agent_task_renderer.py`, `contract.ts`: 13 file bị phụ thuộc (`agent_task_draft.py`, `execute.ts`, `contract.spec.ts`, `server.ts`, các test phase 08-15b), 13 file nền

## Kết luận
- F1, F2, F3, ca (i): xong. Không chạy model thật, không rebuild stack.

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

## F2 — đã sửa ở r2 (user duyệt mở rộng phạm vi, `user-answers-r1.md`)
Nguyên nhân: `vision_agent_loop.py` cộng dồn mọi quan sát vào một `ObservedText` rồi `verify_quotes`, nên chữ chỉ có ở trạng thái trước cũng thành ứng viên. Renderer và contract (`AgentTaskTrace`, `trace_hash`, schema `verified_text`) giữ nguyên.
- `apps/control-plane/application/vision_agent_loop.py`: mỗi vòng `seen = ObservedText(); seen.add(bound.observation)` (chỉ quan sát cuối, tức ngay trước khi model kết luận, sau thao tác cuối); chú thích nêu lý do. Không đổi import.
- `tests/test_vision_verified_text.py`: `ChangingPageWorker` + `test_text_only_an_earlier_observation_showed_is_not_a_candidate` ("2 viec, 1 da xong" ở quan sát trước bị loại và đếm `dropped`; "3 viec, 1 da xong" ở quan sát cuối vẫn là ứng viên).
Chứng minh (container, `-k earlier_observation`):
```
NEW: 1 passed
OLD (bỏ dòng reset): AssertionError  items == [2 viec..., 3 viec...] != [3 viec...]; dropped 0 != 1 -> 1 failed
```
Hệ quả: phiên cũ đã lưu giữ ứng viên cũ (phase 16 r2 dùng phiên mới); `search-results` (F4) không đổi.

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
Container tạm `p15c-pg` (postgres cổng 55437) + `p15c-pytest` (image `auto-at-ui-control-plane`, repo chép vào /tmp/repo, `uv sync --frozen --group dev` không cài basedpyright/ruff/node wheel), `CODEX_BRIDGE_ENABLED=false`:
```
nhóm A (test_vision_agent_loop*, vision_verified_text, qa_p10, vision_agent_task_assessment, agent_task_draft_e2e/_routes, renderer, qa_p11, trace, qa_p08, consistency, qa_p09)
820 passed, 3 skipped, 2 xfailed in 273.99s
nhóm B (agent_task_draft, _inputs, review_guards, qa_p12, qa_p13, qa_p15b, qa_phase14, task_stability)
223 passed in 89.79s
```
r1 (trước F2): 19 file gồm `test_run_routes.py` cho 806 passed, 2 failed do thiếu DB cổng 5432 trong container (môi trường; host `test_run_routes.py` 4 passed). Không đụng ở r2.
Host: `test_codex_bridge_benchmark.py` + `test_vision_verified_text.py` -> `22 passed, 7 skipped` (manifest đã refresh ở r1, không lệch thêm). Worker: `npm.cmd run typecheck` sạch; `contract.spec.ts` + `observability.spec.ts` 20 passed, 1 skipped (r1).

## Lỗi ngoài phạm vi
- `benchmark/vision/codex/manifest.json` đã drift trước phase này ở 4 file nêu trên (đã refresh theo hướng dẫn prompt).
- F4 (`search-results` 0 ứng viên): không sửa, theo plan.

## GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi import (r2 cũng không đổi import). `workers/playwright/src/contract.ts` vốn chưa thuộc graph nào (hợp đồng thực thi chung, không phải vision worker); không nhồi vào `playwright-vision-worker`, gợi ý lập graph riêng nếu cần.
- file mới đã đưa vào graph: không có
- `hgraph check` (chạy lại sau r2): `8 graph, 559 file source / ✔ Không có vấn đề.`
- `hgraph check --changed`: `File vừa đổi: 72`, `✖ [uncovered-changed]` liệt kê toàn đường dẫn tiền tố `auto-at-ui/` (vd `auto-at-ui/apps/control-plane/agents/prompts/agent_loop.py`, `.../agents/shared/evidence.py`): false positive đã biết (git root ở thư mục cha).

Dọn dẹp (r1 và r2): `docker rm -f p15c-pg p15c-pytest` đã chạy, `docker ps -a | grep p15c` = 0; không còn container/tiến trình nào của tôi.
