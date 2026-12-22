# Phase 2 (B3) - test report - QA r1

QA VERDICT: PASS (kèm hai điểm chưa kiểm bằng mắt / ghi nhận, nêu bên dưới)

Bảng case: `test-cases.md` (28 case chạy: 25 pass, 0 fail, 3 chỉ ghi nhận: TC-10, TC-15, TC-28; 4 mục chưa test được).

## Môi trường

- Máy Windows 11, Docker (engine Kiri). Stack local đang chạy; `playwright-worker`, `control-plane`, `dashboard` do phiên chính rebuild khoảng 19:49 (giờ máy), `temporal-worker` không rebuild (không đổi trong phase này).
- Đã xác nhận trong container: `server.ts` có `duration_ms`; `execute.ts` có `playwrightEvidenceModes` và `?? false`; `execution.py` trong control-plane có `trace_on_success: bool = False`; bundle dashboard build chứa `trace_on_success:!1,video_on_success:!1`.
- Auth: header `X-Tenant-Id: demo-tenant`, `X-Actor-Id: qa`, `X-Actor-Roles: tenant_admin`. Đích run: chỉ `http://task-target:7300/todos`. Không chạm `localhost:1000`, mongchiton.vn hay site ngoài. Không docker compose, không rebuild/restart.
- Dữ liệu QA đã tạo trong database local: 1 project, 2 test case, 3 run (id ở `test-cases.md`).

## Tiêu chí 11 - bằng chứng

Lệnh (SELECT):

```
docker exec auto-at-ui-postgres-1 psql -U auto_at -d auto_at -c "select run_id, count(*) filter (where kind='trace') trace, ... from artifacts where run_id in (...) group by run_id"
                run_id                | trace | video | shot | rlog | manifest | total
 0e879ac6-9fb6-4a57-aea7-3623667da1aa |     0 |     0 |    1 |    1 |        1 |     9    <- run pass
 2ae5b46d-46f9-432b-aa61-f59de28d5b55 |     1 |     1 |    1 |    1 |        1 |    11    <- run hỏng có chủ đích
 55c15623-ebe7-4e1c-8fee-b6c909dd2b53 |     1 |     1 |    1 |    1 |        1 |    11    <- run hỏng thứ hai (ngoài ý muốn)
```

(`reports/phase-02/psql-artifacts.txt`). Khớp danh sách API `GET /runs/{id}/artifacts`. Kích thước run hỏng: trace 41 931 B, video 49 693 B; phần trace + video bị bỏ ở run pass trên fixture này khoảng 90 KB (nền plan 3,8 MB mỗi run là trên các run lớn hơn).

Phản hồi `POST /runs` không có `artifact_policy` trả về `trace_on_success:false, video_on_success:false, screenshot_on_success:true`.

## Log worker

`docker logs auto-at-ui-playwright-worker-1` (lưu `worker-docker-logs-qa.txt`): ba run cho 3 `runner.request.accepted`, 3 `runner.browser.started`, 3 `runner.execution.completed`, 2 `runner.step.failed` (warn). `grep -c "runner.step.completed\|runner.evidence"` = 0. `duration_ms`: 683 (pass), 3746 (hỏng), 1737 (hỏng 2). `runner-log.jsonl` của run pass (tải qua API artifact): `runner.step.started` x2, `runner.step.completed` x2, `runner.evidence.collection_started`, `runner.evidence.collection_completed`, `runner.browser.started`, `runner.validation.completed`, `runner.execution.terminal`, `artifact.runner_log.created`.

## Staging

`docker exec auto-at-ui-playwright-worker-1 ls -la /artifacts/<run>`: run pass chỉ còn thư mục `video/` rỗng (0 file); run hỏng còn một `.webm` khớp artifact `video` (đã được giữ, hành vi sẵn có: staging của run hỏng không bị xoá sau khi tải lên). Cả volume có 393 file `.webm` từ các run trước.

## Live screen stream

Gọi tới worker đang chạy (từ trong container, không cần phiên thật): `session_unavailable` -> 422, log `info`. Sai secret -> 401, log `warn`. `session_busy` kiểm trong container bằng `qa-screen-stream.spec.ts` (server HTTP thật trong tiến trình test, 5 người xem): `info`. Các từ chối khác (`scope_mismatch`, `stale_fencing_token`, `authentication_failed`, route sai) vẫn `warn`.

## Test trong container worker (có `/ms-playwright`)

| Bộ | Kết quả | File output |
|---|---|---|
| 5 file gốc trong image (execute-results, observability, contract, vision-observability, execute-results.qa) | 46 pass, 13 fail (12 do image không có `/packages/contracts/fixtures`, 1 là spec cũ trong image) | `worker-container-test.txt` (cắt 60 dòng cuối) |
| `execute-results.spec.ts` bản trong image | 8 pass, 1 fail ở :165: nhận danh sách kind không có `playwright-4/5` | `worker-container-old-spec.txt` |
| `execute-results.spec.ts` bản cây làm việc (sau r1b) | 10 pass | `worker-container-new-spec.txt` |
| `contract.spec.ts` bản cây làm việc + fixture chép vào `/tmp` | 19 pass | `worker-container-contract.txt` |
| `qa-screen-stream.spec.ts` | 7 pass | `worker-container-screen-stream.txt` |

Image worker chứa bản `execute-results.spec.ts` cũ (build trước r1b), nên bản cũ fail ở :165, đúng như dự đoán; r1b mới chỉ suy ra danh sách kind, nay đã khớp với run thật (`playwright-2`, `playwright-3`). Test `a one-test spec keeps trace and video when the policy asks for them on success` (mới ở r1b, chạy lần đầu trong container) pass. Các file tạm của tôi trong `/tmp` của container đã xoá.

Host: `uv run pytest ... -k "default_artifact_policy or fixtures_that_state or verification_run_keeps"` -> `3 passed, 31 deselected`. `node --test app/run-api.test.ts` (dashboard) -> 4 pass, 0 fail, gồm test payload của trang projects.

## Graph

```
hgraph check            -> exit 0, "10 graph, 745 file source / Không có vấn đề."
hgraph check --changed  -> exit 1, "File vừa đổi: 212", ✖ [uncovered-changed] ... (đầu ra: hgraph-qa.txt)
```

`--changed` báo 212 file vì cả cây làm việc đang có thay đổi chưa commit của nhiều phase trước, trong đó có file phase 2. Phase 2 không thêm, không xoá file. Mọi file phase 2 đã grep đều có trong graph: `execute.ts`, `server.ts`, `vision-http.ts`, `contract.spec.ts`, `observability.spec.ts`, `vision-observability.spec.ts`, `execute-results.spec.ts` (playwright-vision-worker); `execution.py` (3 graph); `generation.py` (2); `projects/page.tsx` (checklist-dashboard, vision-dashboard); `run-api.test.ts` (2); `test_execution_contract_fixtures.py` (3); `test_agent_task_review_guards.py` (agent-task-draft, checklist-upload). Đây là dương tính giả đã biết, nhưng theo quy tắc cổng thì lệnh chưa sạch: để phiên chính quyết định có chấp nhận.

## Chưa test được

- Xem bằng mắt trang chi tiết run (TC-15): dashboard bắt đăng nhập, không có tài khoản cho QA, không tạo tài khoản. Đã kiểm thay thế: mọi endpoint trang dùng trả 200 cho run pass và run hỏng, danh sách artifact đúng, zip đúng nội dung, trang `/runs/{id}` trả 200, mã component chỉ `map` qua danh sách. Rủi ro còn lại: giao diện thật khi thiếu trace/video.
- Bấm "tạo run" trên `/projects` (cùng lý do): thay bằng code + bundle đã build + test.
- Run kiểm chứng bản nháp giữ trace khi pass (`generation.py`): cần LLM và luồng phê duyệt; chỉ có unit test.
- `session_busy` qua phiên vision thật của stack: thay bằng spec trong container.

## Quan sát cho phiên chính (không phải lỗi của tiêu chí)

1. `runner.browser.started` vẫn ghi ở cả stdout (info) và runner-log (be-developer r1 đã nêu). Muốn đạt triệt để mục tiêu 1 thì xoá nốt dòng đó.
2. Chữ trên trang chi tiết run (`artifacts-section.tsx`) vẫn nói "Preview the video or screenshot ... Download the ZIP for the full trace" kể cả khi run pass không có video, trace. Chỉ là chữ.
3. Image worker (build trước r1b) chứa `execute-results.spec.ts` cũ; lần rebuild sau sẽ có bản mới.
4. `contract.spec.ts` trong image không chạy được nếu không có `packages/contracts/fixtures` (đã có từ trước phase này).
5. Dòng staging: run hỏng giữ lại `.webm` trong `/artifacts/<run>/video` (hành vi sẵn có, không phải do phase 2).

Stress test: không cần - thay đổi chỉ là giá trị mặc định, mức log và một trường `duration_ms`.
