STATUS: PASS

# Phase 16 r2 — end-to-end trên fixture task-ui (be-developer)

CONTEXT_CHECK
- conventions: `docs/code-standards.md` (chỉ mục) + `AGENTS.md` (đọc nguyên văn); repo không có `docs/api-conventions.md`
- graphs: `task-ui-stability`, `agent-task-draft`, `vision-agent-loop` (đọc qua `hgraph brief`; r2 sửa văn bản của hai graph đầu)
- blast radius: `hgraph brief scripts/run_agent_task_draft_e2e.py tests/test_agent_task_draft_e2e.py`: 1 file bị phụ thuộc (`tests/test_qa_p15c_fixes.py`), 10 file nền

Dữ liệu chạy: `.pytest-artifacts/task-draft-e2e/r2/` (gitignore): `state.json`, `events.jsonl` (id, độ dài, mã lỗi; không có giá trị), `summary.json`, `artifacts/`, `hgraph-check-changed.txt`.
HEAD `d7d2b06` + thay đổi chưa commit (phase 02-16, gồm 15c). Prompt `agent-loop-v4`. Model `claude_cli / claude-opus-5-5`. Stack theo prompt (image control-plane/temporal-worker/playwright-worker đã build lại, worker 2 GiB); dashboard image cũ (4b kiểm qua `GET .../test-draft/inputs`). Fixture `http://task-target:7300` + container thứ hai `auto-at-ui-task-target-e2e` (đã xoá cuối lượt). Bridge `auto-at-ui-claude-bridge-1` Up cả lượt, không cần xuất token/khởi động lại.

## Kết luận

PASS. F1, F2, ca (i), F3 (danh sách khai báo mới) đều xác nhận trên stack thật:
- Ba test đã duyệt (`login-success`, `todo-add`, `search-results`) chạy lại qua `POST /api/v1/runs` sau `POST /__reset`: 15/15 `passed` (r1: 10/15, todo 0/5, và không chạy lại được qua API).
- Ca âm a-j đúng kết quả mong đợi (i = `assessment_not_achieved` theo quyết định user).
- Quét DB/log/artifact: không có giá trị ngoài danh sách khai báo mới.
- Lỗi chưa giải thích: không có.

Ba điều cần phiên chính biết (không phải ESCALATE theo tiêu chí phase):
1. F4 vẫn còn, đã đo: `search-results` giờ có 2 ứng viên (r1: 0) nhưng cả hai là `control_name` ("Từ khoá", "Tìm"); test assert điều khiển hiện, KHÔNG assert kết quả tìm. `passed` của test này vẫn không chứng minh kết quả tìm kiếm. Không sửa (nợ đã biết).
2. F5 (mới, sản phẩm, không sửa): test sinh ra assert chữ lấy từ chính phiên, kể cả chữ chứa giá trị gõ ở phiên (vd `hoàn thành: <tên việc>`). Khi người yêu cầu nhập GIÁ TRỊ KHÁC lúc xin draft (ca marker, 12 ký tự khác chữ agent đã gõ), test sinh ra `failed` 2/2 (`generated.spec.ts:13`, `getByText('hoàn thành: <giá trị task>')` không thấy). Giá trị chỉ nhập lúc xin draft thì quả thực vắng ở DB phiên (đó là mục đích ca marker), nhưng assertion không đi theo giá trị mới. Code liên quan: `apps/control-plane/application/agent_task_renderer.py` (`_candidate_lines`) ghép ứng viên `verified_text` có chứa giá trị cũ. Ghi ở đây để phiên chính quyết (có tham số hoá/loại ứng viên chứa giá trị gõ hay không). Không tính vào tỉ lệ 3 test chính (marker là phép thăm dò, không phải test cần ổn định).
3. `uv run ruff check .` toàn repo báo 1 lỗi ngoài phạm vi: `benchmark/vision/accuracy/run.py:292` E501 (docstring dài 104 ký tự). File này bị sửa bởi phiên khác trong lượt (mtime 14:39, hunk `retain_panels` +16 dòng, không có trong git status đầu lượt, không phải của phase 16). Các file của phase 16: `ruff check` sạch. Không sửa vì ngoài phạm vi.

## Việc đã làm (file)

| File | Việc | Lý do |
|---|---|---|
| `scripts/run_agent_task_draft_e2e.py` | (1) thay `worker_execute` (gọi `/execute` thẳng) bằng `api_rerun`: `POST /api/v1/runs` với request đã lưu của run đầu bỏ `traceparent`, rồi `wait_run`; dùng cho `reruns` và ca (b). (2) thêm `--project-suffix` + `apply_project_suffix` (đổi tên hai project phụ). (3) khoá idempotency của draft thêm 8 ký tự đầu id phiên. (4) thêm phiên `e2e-c`, ca (c) dùng phiên đó. | (1) F1 đã sửa, yêu cầu của r2. (2) ở lượt chạy đầu ca (g)/(b) trả `assessment_inconsistent` ngoài ý muốn: project `Task UI e2e` còn phiên r1 (gồm 1 `not_achieved` của ca c r1), nhóm 6/7 = 0,857 < 0,9. (3) ca d/e/f dùng lại khoá của lần `positive marker-todo` nên replay 200 thay vì tạo draft mới. (4) ca (h) đã xoá bằng chứng của `e2e-0` và `e2e-1/2` đã có draft, nên (c) cần phiên mới. |
| `tests/test_agent_task_draft_e2e.py` | thêm 2 test: `test_project_suffix_renames_only_the_two_scratch_projects`, `test_api_rerun_posts_the_stored_request_without_traceparent_and_waits` | hành vi mới kèm test |
| `docs/graphs/task-ui-stability.md`, `docs/graphs/agent-task-draft.md` | sửa đoạn "chạy lại qua `/execute`" thành `POST /api/v1/runs`, thêm ghi chú `--project-suffix`, F1 đã sửa | graph khớp code |

Impact inventory: Database: không đụng (không migration; script chỉ `SELECT` qua `docker exec psql`). Contract/API: không đổi, không code sản phẩm đổi. Caller của hàm đổi: `worker_execute` bị bỏ, `grep` toàn repo không còn nơi gọi. `benchmark/task_ui/stability.py` và `tests/test_task_stability.py` không đổi ở r2.

## Bảng tiêu chí

| # | Tiêu chí | Kết quả | Bằng chứng |
|---|---|---|---|
| 1 | 3 task: phiên `achieved` -> draft -> B duyệt -> run `passed` | ĐẠT 3/3 | bảng "ID" dưới |
| 2 | chạy lại >= 5 lần sau reset, passed >= 90% | ĐẠT: login 5/5, todo 5/5, search 5/5 (100%, qua `POST /api/v1/runs`; search xem F4) | `summary.json`; `rerun_summary` `stable: true` ×3 |
| 3 | ca âm a-j | ĐẠT cả 10 (i theo quyết định user) | bảng "Ca âm" |
| 4 | quét nơi lưu giá trị | ĐẠT: không giá trị nào ngoài danh sách khai báo mới | mục "Quét" |
| 4b | form hiện độ dài | ĐẠT (qua API; dashboard image cũ) | `inputs`: login `[4, 8]`, todo `[12]`, search `[4]`; project cờ tắt: `owned=false`, `lengths=[]`; ca g: 409 `input_value_not_allowed` |
| 5 | hai actor thật | ĐẠT | requester `task-e2e-requester` (contributor), reviewer `task-e2e-reviewer` (reviewer), `demo-tenant`; ca d (cùng người) 409 |
| 6 | báo cáo chạy | xem "Số liệu" | |
| 7 | test tự động | ĐẠT | mục "Kiểm thử" |
| 8 | graph | ĐẠT: `hgraph check` exit 0; `--changed` false positive đã biết | mục GRAPH_UPDATE |

### Tiêu chí 1: ID (giá trị che)

| Task | Phiên | Draft | Test case | Run đầu | Run đầu | Ứng viên | Lượt model (dòng `visual_agent_steps`) |
|---|---|---|---|---|---|---:|---:|
| login-success | `f9259bdf-a60d-432b-b5fc-2b9f20af7b3f` | `ed008c77-68d2-422b-911b-d5fed1e63eac` | `generated-ed008c77-…` | `5ce3296e-7031-46d5-972a-34aeed2d4dd3` | passed | 3 | 2 |
| todo-add | `21bf0467-8e61-4d61-93a3-63d3c395e4f7` | `1f91174d-271f-4077-bbd2-64c19307493d` | `generated-1f91174d-…` | `c49196e5-8d19-4a6d-ab21-f8c7d2c3eeeb` | passed | 3 | 2 |
| search-results | `57bcf160-5e5d-4619-a024-13cd0a92fccb` | `48745d2a-d545-4744-bdfa-c6649c47fc35` | `generated-48745d2a-…` | `af88aea7-6440-4c56-8549-f989d2445b98` | passed | 2 (hai `control_name`, F4) | 2 |

Source: `generated_test_drafts.playwright_test_source` chứa `demo`/`Demo1234` (login), `Viết báo cáo` (todo), `balo` (search) theo thiết kế (che ở đây). Mỗi lần reset fixture ngay trước khi duyệt (script).

Chạy lại (qua `POST /api/v1/runs`, `POST /__reset` trước mỗi lần), tất cả `passed`:
- login: `b894167c`, `c262b690`, `fb9de883`, `210ea0af`, `25f2a857`
- todo: `d4af4678`, `1b0e9a17`, `424a5971`, `c3d24b83`, `cebcc9ce`
- search: `393e28b0`, `55e2f311`, `1a45e60c`, `b4e3fcb5`, `b0392c6a`
(id ngắn 8 ký tự đầu; đầy đủ trong `state.json`). F1 xác nhận hết: 15/15 run tạo bằng route `POST /api/v1/runs` (route thêm `traceparent`) đi hết đường tới worker và ra verdict.

### Tiêu chí 3: ca âm

| Ca | Mong đợi | Thực tế | Bằng chứng |
|---|---|---|---|
| a | `/broken` -> không draft | đúng: `broken-save` (`ff0bc0fe-ea36-4c66-bbcd-d49d658e4153`) và `broken-counter` (`ddde0ccf-5494-4e1f-8c08-70df2463fc0c`), cả hai phiên `not_achieved` -> 409 `assessment_not_achieved` | events `check a` |
| b | đổi chữ sau khi duyệt -> run `failed` | đúng: draft `55977f3b-12c8-4e5c-8bd1-d42bb3dd0b9c` (phiên `368f87f0-9623-4f1c-b8e7-e24022ea1929`) chạy đầu `b3f35d33-1929-4b3a-a761-93a0bc6d3abb` passed; `POST /__mode?broken=1` rồi chạy lại qua `POST /api/v1/runs` `b4de3ea8-a278-4c2a-adcd-fc8d44968d09` = `failed` | events `bj_healthy_run`, `b` |
| c | không nhất quán -> `assessment_inconsistent` | đúng: nhóm 5 phiên (4 achieved, 1 not_achieved), agreement 0,8 < 0,9; phiên `bdea0c32-1002-4175-ba4c-7284d4b4a1c8`; phiên `not_achieved` = `da37130c-ed0d-4482-bb52-66660bdb2472` | `c_report` |
| d | cùng người -> từ chối | đúng: 409 `reviewer_must_differ_from_requester` | |
| e | contributor duyệt -> từ chối | đúng: 404 (không lộ lý do) | |
| f | thiếu xác nhận -> từ chối | đúng: 409 `disposable_credentials_ack_required`; draft vẫn `pending_review`, không run (`def_still_pending ok`) | |
| g | cờ tắt + bước `type` | đúng: 409 `input_value_not_allowed`; `inputs`: `owned=false`, không độ dài. Cờ project `Task UI e2e r2` bật lại ngay (`finally`) | |
| h | bằng chứng hết hạn | đúng: `DELETE .../operation-frames` 204 rồi 409 `evidence_expired` | |
| i | nhãn "Password" | đúng theo quyết định user: phiên `4936cbf6-07ae-4268-be85-3ce841fe49ed` `blocked` ở agent -> 409 `assessment_not_achieved`; `locator_unavailable` chỉ chứng minh ở ca DB | |
| j | `revised-draft` cho test có giá trị | đúng: draft `9497cbaf-d47c-464c-bfde-97cc1a3df996` (phiên `1d3773b5-9dbc-492e-8587-4fa899eabe52`) đã duyệt khi fixture đang đổi chữ -> run `72eb609e-b397-43aa-a58f-a743f9087ea2` `failed` -> `POST /runs/{id}/revised-draft` 409 `credentials_in_source`. Preflight lỗi: ca DB `test_j_...` | |

Ghi chú về các lần chạy ca không sạch (đều còn trong `events.jsonl`, ok=false): (1) `g` và `bj` lần đầu trả `assessment_inconsistent` vì project cũ còn phiên r1 (xem bảng file) -> chạy lại trong project `Task UI e2e r2`; (2) `def` lần đầu 200 thay vì 201 (replay idempotent của draft `positive marker-todo`) -> phiên marker mới + khoá có id phiên. Cả hai là lỗi của script/dữ liệu, không phải sản phẩm.

### Tiêu chí 4: quét nơi lưu giá trị

Lệnh: như r1 (`scripts/run_agent_task_draft_e2e.py ... scan`): mỗi giá trị (thô, thoát ASCII JSON, JSON-trong-JSON), với từng bảng trong 30 bảng public (mọi bảng trừ `alembic_version`): `SELECT '<bảng>', j.key FROM <bảng> x, json_each_text(row_to_json(x)) j WHERE position($q$<giá trị>$q$ IN j.value) > 0` qua `docker exec -i auto-at-ui-postgres-1 psql`. Log `--since 3h`: control-plane, temporal-worker, playwright-worker, claude-bridge.

| Giá trị | Bảng.cột có giá trị | Ngoài danh sách khai báo? |
|---|---|---|
| `Demo1234` (8 ký tự, login, có trong câu task) | `generated_test_drafts.playwright_test_source`, `test_cases.specification`, `test_runs.request`, `outbox_events.payload` + chữ tự do `visual_exploration_sessions.task_assessment`, `visual_agent_steps.memory`, `visual_agent_steps.evaluation_previous_goal` | KHÔNG: bốn nơi đầu đúng danh sách; ba cột chữ tự do là điều kiện sử dụng đã chấp nhận (ADR-047, phase 15c: giá trị có trong câu task) |
| `Viết báo cáo` (12 ký tự, todo, có trong câu task) | bốn nơi trên + `task_assessment`, `visual_agent_steps.memory`, `.evaluation_previous_goal`, `.next_goal` | KHÔNG (như trên) |
| `balo` (4 ký tự, search, có trong câu task) | bốn nơi trên + cùng bốn cột chữ tự do | KHÔNG (như trên) |
| marker `ZQ4471-todo1` (12 ký tự, chỉ nhập lúc xin draft; phiên `3833cd17-64f7-4d7f-b1a1-6fdc7b2effb7`, draft `81267bb8-bcfe-4ffc-bae1-a6fb32b02c61`, run `ea7cbb7a-50c2-4be8-885f-2abaf207b7b8`) | chỉ bốn nơi khai báo; `visual_exploration_sessions`, `visual_agent_steps`, `audit_events`, `generation_requests` sạch | KHÔNG; đúng điều kiện đã ghi: giá trị chỉ nhập lúc xin draft thì không vào DB phiên |

`must_be_clean_hits` (`audit_events`, `generation_requests`, `visual_*` ngoài cột chữ tự do) = rỗng cho cả bốn giá trị; `unexpected` = rỗng. Log: 0 lần cho cả bốn giá trị ở cả bốn container.

Artifact (tải qua `GET /runs/{id}/artifacts/{artifact_id}`, giải nén trace, tìm byte; `unexpected_members` = rỗng cả bốn lần):

| Run | Giá trị có trong | Ngoài kỳ vọng (ADR nơi 9/10)? |
|---|---|---|
| login (passed) | `0-trace.trace`, `test.trace`, `resources/src@*.txt`, `0-trace.network`, `resources/<sha1>.dat` | không |
| todo (passed) | `0-trace.trace`, `test.trace`, `resources/src@*.txt`, `resources/*.html`, `0-trace.network` | không |
| search (passed) | cùng, `resources/*.html` (hai), `0-trace.network` | không |
| marker (failed) | `0-trace.trace`, `test.trace`, `resources/src@*.txt`, `resources/*.html`, `0-trace.network`, `resources/<sha1>.dat`; `playwright-output` (3860 byte) KHÔNG chứa marker | không |

`0-trace.stacks`: không có giá trị. Không quét: workflow history Temporal (24 giờ, nơi 5), Loki/fluent-bit, nội dung ảnh (`playwright-3` png không quét byte; r1 đã xem một ảnh bằng mắt).

## Số liệu (tiêu chí 6)

- HEAD `d7d2b06` (+ thay đổi chưa commit), prompt `agent-loop-v4`, model `claude_cli / claude-opus-5-5`.
- Số phiên tạo trong r2: 17 (12 dùng trong kết quả cuối + 5 bị thay: `e2e-0/1/2` và `pw-label` trong project cũ, `marker-todo` đầu `83d8f233`). Mỗi phiên 2 dòng `visual_agent_steps` (2 lượt model), 25-36 giây; tổng ~34 lượt.
- Phiên kỳ vọng `achieved` (12 phiên trong state: pos ×3, marker, e2e-0/1/2/c): 8/8 `achieved`. `pw-label`: `blocked` (đúng ca i). `neg-a` ×2 và `e2e-broken`: `not_achieved` 3/3 như kỳ vọng.
- `achieved` có ứng viên assertion: 8/8 = 100% (r1: 75%; search 0 -> 2 ứng viên). Chú ý: 2 ứng viên của search chỉ là tên điều khiển (F4).
- Draft tạo được trên phiên `achieved` được yêu cầu: 6/6 draft đầu (login, todo, search, e2e-1, e2e-2, marker) + marker của ca def = 7/7 (+ draft marker lần đầu của `positive`).
- Run đầu `passed` trên fixture lành, test không đổi giá trị: 4/4 (login, todo, search, e2e-1). `failed`: e2e-2 (cố ý, ca j) và marker ×2 (F5, giá trị khác). 
- Chạy lại sau reset: 15/15 = 100% (r1: 10/15).
- Run qua `POST /api/v1/runs` (route thêm `traceparent`): 16 chạy lại + ca (b) đều đến worker; 0 `errored` (r1: 5/5 `errored`).
- Lỗi chưa giải thích: không có.
- Chỉ đo trên fixture đơn giản, một model; không suy ra cho FE thật (phase 05).

## Dữ liệu để lại trên stack

- Project `Task UI e2e` và `Task UI e2e password label` (r1, cùng id) còn nguyên nhưng không dùng thêm; project mới `Task UI e2e r2` (`c3dc67d5-753b-4a06-85be-…`) và `Task UI e2e password label r2` trong `demo-tenant`. Cờ `vision_owned_test_target` của "Task UI fixture" không đụng (true); của `Task UI e2e r2` tắt rồi bật lại trong ca g (true).
- 17 phiên r2, 7 draft (6 đã duyệt + run), 16 + 3 run từ `POST /runs`/duyệt (xem `state.json`).
- Container `auto-at-ui-task-target-e2e` đã xoá; `p16r2-pg`, `p16r2-pytest` đã xoá (`docker ps -a | grep` = 0). Container `agent-task-fixture-postgres` có sẵn trên stack (port 127.0.0.1:55437 refused từ host Windows: dải reserve), không đụng. Không đụng `up/down/restart` stack.

## Kiểm thử (output thật)

```
$ uv run ruff check scripts/run_agent_task_draft_e2e.py tests/test_agent_task_draft_e2e.py   (và tests scripts)
All checks passed!

$ uv run ruff check .
E501 Line too long (104 > 100)
   --> benchmark\vision\accuracy\run.py:292:101
Found 1 error.            # file ngoài phase 16, sửa bởi phiên khác trong lượt; không phải của tôi
```

Container tạm (`p16r2-pg` postgres cổng 55437 + `p16r2-pytest` image `auto-at-ui-control-plane`, repo chép vào `/tmp/repo`, `uv sync --frozen --group dev --no-install-project` bỏ `basedpyright`/`ruff`/`nodejs-wheel-binaries`), `CODEX_BRIDGE_ENABLED=false`, `-p no:cacheprovider`:
```
# e2e + task_stability
70 passed, 5 warnings in 31.89s
# phase 08-15c + 12 + 14 + 16 (agent_task_*, qa_p08..p15c, qa_phase14, generation_policy_audit, reporting_event_processor, task_stability, vision_verified_text) — gồm 2 test mới
882 passed, 26 skipped, 2 xfailed, 20 warnings in 252.14s (0:04:12)
# 26 skipped = 23 ca test_qa_p15c_fixes.py:52 (worker node_modules/tsx không có trong container) + 3 ca cần node; chạy ở host bên dưới
# phase 02-10 agent loop (task_assessment, agent_loop, agent_loop_qa, evidence_flags, safety, engine_selection)
344 passed, 6 warnings in 134.37s (0:02:14)
```
(Một lần chạy lại cùng nhóm bị `Bus error (core dumped)` do container, chạy lại sạch ở trên; một lần đầu 845 passed trước khi thêm ca.)

Host Windows (có `node`; ca DB skip vì cổng 55437 không tới được từ host):
```
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_qa_p15c_fixes.py tests/test_qa_p11_agent_task_renderer.py tests/test_agent_task_renderer.py -q
201 passed, 8 skipped, 1 xfailed, 1 warning in 64.11s     # 8 skip = ca DB (đã chạy ở container)
$ CODEX_BRIDGE_ENABLED=false uv run pytest <5 file gồm e2e + task_stability> -q
255 passed, 26 skipped, 1 xfailed, 5 warnings in 105.20s
$ cd apps/dashboard && npm.cmd run typecheck && npm.cmd test
tsc --noEmit  (không lỗi)
ℹ tests 80 / pass 80 / fail 0
```
Không chạy bộ Python đầy đủ (không bắt buộc) và không chạy lại `workers/playwright` (không đụng ở r2).

## So sánh với r1

| Chỉ số | r1 | r2 |
|---|---|---|
| Chạy lại | 10/15 (todo 0/5) qua `/execute` | 15/15 qua `POST /api/v1/runs` |
| Run từ `POST /runs` cho test sinh ra | 5 `errored` + 2 kẹt `queued` (F1) | 0 lỗi |
| `achieved` có ứng viên | 6/8 (75%) | 8/8 (100%); search 0 -> 2 (chỉ tên điều khiển, F4) |
| Giá trị ngoài danh sách khai báo | CÓ (network/.dat, chữ tự do) | KHÔNG (danh sách mới đã gồm) |
| Ca i | `assessment_not_achieved` lệch kỳ vọng cũ | `assessment_not_achieved` = kỳ vọng mới |
| Marker run | failed (F2) | failed (F5: assertion không theo giá trị mới) |

## GRAPH_UPDATE
- graph đã cập nhật: `task-ui-stability` (đoạn phase 16: chạy lại qua `POST /api/v1/runs`, `--project-suffix`), `agent-task-draft` (F1 đã sửa, 15/15 qua API). Không thêm/xoá file, không đổi import nên không `sync`.
- file mới đã đưa vào graph: không có (`hgraph which`: `scripts/run_agent_task_draft_e2e.py` -> `task-ui-stability`, `tests/test_agent_task_draft_e2e.py` -> `agent-task-draft`).
- `hgraph check`: `hgraph check — 8 graph, 560 file source` / `✔ Không có vấn đề.` (exit 0).
- `hgraph check --changed`: exit 1, `File vừa đổi: 74`, `✖ [uncovered-changed]` liệt kê đường dẫn có tiền tố `auto-at-ui/` (vd `auto-at-ui/apps/control-plane/agents/prompts/agent_loop.py`, `.../agents/shared/evidence.py`, `.../api/v1/routes/runs.py`); false positive đã biết (git root ở thư mục cha, file tracked chưa commit). File của tôi không nằm trong danh sách (`grep` = 0). Toàn văn: `.pytest-artifacts/task-draft-e2e/r2/hgraph-check-changed.txt`.
