STATUS: ESCALATE

# Phase 16 — end-to-end trên fixture task-ui (be-developer, r1)

CONTEXT_CHECK
- conventions: `docs/code-standards.md` (chỉ mục) + `AGENTS.md` (đọc nguyên văn); repo không có `docs/api-conventions.md`
- graphs: `task-ui-stability`, `vision-agent-loop`, `agent-task-draft` (đọc trước khi sửa; cập nhật cả ba)
- blast radius: `hgraph brief` cho `scripts/run_task_stability.py`, `benchmark/task_ui/stability.py`, `tests/test_agent_task_draft_routes.py`, `application/agent_task_draft.py`: 9 file bị phụ thuộc (route `vision.py`, các test phase 08-15b, `tests/test_task_stability.py`), 28 file nền. File tôi sửa (`stability.py`) chỉ có hai nơi gọi: `scripts/run_task_stability.py`, `tests/test_task_stability.py`.

Dữ liệu chạy: `.pytest-artifacts/task-draft-e2e/r1/` (gitignore): `state.json`, `events.jsonl` (id, độ dài, mã lỗi; không có giá trị), `summary.json`, `artifacts/` (trace/screenshot tải về), `hgraph-check*.txt`.
HEAD `d7d2b06` + thay đổi chưa commit của phase 02-16. Prompt `agent-loop-v4`. Model `claude_cli / claude-opus-5-5`. Fixture: `http://task-target:7300` (healthy) và container thứ hai `auto-at-ui-task-target-e2e` (đã xoá cuối lượt).

## Kết luận

ESCALATE vì ba điều đo được (chi tiết ở các bảng):
1. `todo-add`: test đã duyệt fail 6/6 lần chạy (1 lần đầu + 5 lần chạy lại sau `POST /__reset`), dưới ngưỡng 90% (tiêu chí 2). Nguyên nhân là lỗi code sản phẩm F2, không phải fixture.
2. Giá trị mẫu xuất hiện ngoài danh sách khai báo (tiêu chí 4): (a) trong `0-trace.network` và `resources/*.dat` của trace khi trang gửi form; (b) trong văn bản tự do của phiên (`task_assessment`, `visual_agent_steps.memory/...`) khi giá trị có trong câu task do tác giả viết. Giá trị marker chỉ do người yêu cầu nhập lúc xin draft thì KHÔNG vào DB phiên.
3. F1: không chạy lại test đã duyệt được qua `POST /api/v1/runs` trên stack này (tiêu chí 2 phải đo bằng worker `/execute`).

Mọi ca âm (a)–(j) cho kết quả mong đợi, trừ (i) khác dạng (xem tiêu chí 3). Không sửa code sản phẩm phase 08-15.

## Lỗi code sản phẩm tìm thấy (báo, không sửa)

| ID | Chỗ | Mô tả | Bằng chứng |
|---|---|---|---|
| F1 | `apps/control-plane/api/v1/routes/runs.py:268` (`runner_config["traceparent"] = trace.traceparent()`) và `workers/playwright/src/contract.ts:85` (`hasExactKeys(value, ["mode","playwright_test_source","source_hash","allowed_origins"])`) | `POST /api/v1/runs` luôn thêm `traceparent` vào `runner_config` (middleware luôn tạo trace context, `main.py:62`), còn worker đòi đúng 4 khoá của chế độ source: mọi run tạo bằng `POST /runs` cho test sinh ra đều `errored` ("Generated source blocked by execution policy", `policy_reason` = `invalid playwright_test_source runner configuration`). Chỉ run do `decide` tạo (không đi qua route này) mới chạy được. Hệ quả: không có đường API "chạy lại test đã duyệt" | 5 run `errored` (`4a20799e`, `c9811bc9`, `7dec2956`, `ce9e2ba1`, `82573d27`, 3 s mỗi lần); 2 run `b93b81dd`, `c551e805` (request chỉ có `traceparent`) kẹt `queued` do workflow retry `validation_failed` |
| F2 | `apps/control-plane/application/agent_task_renderer.py:61-72` (`_candidate_lines`) ghép mọi ứng viên `verified_text` thành assertion SAU thao tác cuối; nguồn ứng viên ở `domain/verified_text.py` (phase 10) không phân biệt chữ thấy TRƯỚC hay SAU thao tác | Task `todo-add` nói bộ đếm đổi từ "2 việc, 1 đã xong" thành "3 việc, 1 đã xong"; cả hai chữ đều là ứng viên, nên test sinh ra assert cả "2 việc, 1 đã xong" sau khi nhấn Thêm và fail lỗi `getByText('2 việc, 1 đã xong')` không tìm thấy, 100% lần chạy | run đầu `43a6a903` + 5 lần chạy lại qua worker, đều `failed`; marker run `b9931cb2` cũng `failed`; dòng lỗi `generated.spec.ts:15` |
| F3 | Trace của Playwright (artifact), `playwright-output` | Khi trang gửi form (login, thêm việc), giá trị gõ nằm trong `0-trace.network` (`postData.params[].value`) và trong `resources/<sha1>.dat` (thân request). Spike phase 07 đo 0 lần ở `0-trace.network` vì trang `data:` không gửi request | scan artifact bên dưới |
| F4 | `agent_task_renderer.py` + `assessment` của `search-results` | `search-results` ra 0 ứng viên 2/2 phiên (`verified_text.items` rỗng dù chữ "Balo laptop" có trên trang); draft vẫn tạo được và test `passed` 5/5 + 1 nhưng chỉ kiểm điều khiển hiện và nhấn Tìm, không assert kết quả (có ghi chú "Task outcome is not asserted" ở `assumptions`/`stop_conditions`). `passed` của test này không chứng minh kết quả tìm kiếm | draft `0e4faff0`; hai phiên `0ba44bc3`, `e93d3cbb` |

## Việc đã làm (file)

| File | Việc | Lý do |
|---|---|---|
| `tests/test_agent_task_draft_e2e.py` (mới, 28 test) | chuỗi yêu cầu → duyệt → test case + run `queued` trên DB PostgreSQL fixture; ca âm a, c, d, e, f, g (hai dạng), h, i, j (hai dạng); ghim danh sách nơi lưu giá trị; kiểm form 4b; hàm trợ giúp của script | tiêu chí 3, 4, 4b, 7 |
| `scripts/run_agent_task_draft_e2e.py` (mới) | kịch bản trên stack thật, chạy theo bước (`setup`, `sessions`, `positive`, `reruns`, `case`, `scan`, `summary`, `teardown`), tiếp tục được từ `state.json`; dựng container fixture thứ hai từ bản sao `server.mjs` có `POST /__mode` (đổi lời chào, đổi nhãn ô thành "Password"); `server.mjs` trong repo KHÔNG đổi | tiêu chí 1-6, ca b và i cần fixture đổi được |
| `benchmark/task_ui/stability.py` | thêm `rerun_summary(statuses)` (số `passed`/số lần, cùng `STABLE_THRESHOLD`); không đổi công thức cũ | tiêu chí 2 |
| `tests/test_task_stability.py` | 5 ca tham số cho `rerun_summary` | thay đổi hành vi kèm test |
| `docs/graphs/agent-task-draft.md`, `task-ui-stability.md`, `vision-agent-loop.md` | thêm đoạn phase 16, `hgraph add`/`sync --apply` | tiêu chí 8 |

Ladder cho file mới (ponytail): (1) không viết file mới được không? Có: dùng thẳng route/hook của stack, nhưng tiêu chí đòi một test chuỗi và một kịch bản tái chạy được, nên cần đúng hai file. (2) Dùng lại: script gọi lại `run_task_stability.py` (HTTP, reset, submit, wait) và `stability.py`; test nhập `world`/`post`/`decide`/`where_is` từ `test_agent_task_draft_routes.py` thay vì dựng lại phiên giả. (3) Cần mới thật: danh sách nơi khai báo (một nguồn: script), `patch_fixture_source` (ca b/i không có chế độ phá sẵn; ưu tiên `/broken` không dùng được vì test đã duyệt gắn với `/login`), quét DB/log/artifact. Không thêm lớp trừu tượng.

Impact inventory: Database: không đụng (không migration; script chỉ `SELECT` qua `docker exec psql`). Contract/API: không đổi; `stability.py` thêm một hàm. Caller của hàm đổi chữ ký: không có (chỉ thêm).

## Ghi chú vận hành (sự cố môi trường, đã xử lý)

- Container `auto-at-ui-claude-bridge-1` đã `Exited (255)` 15 giờ trước (phiên đầu ra `bridge_offline`). Tôi chạy `docker start auto-at-ui-claude-bridge-1` (không `up`/`down`/restart cả stack); sau đó phiên chạy bình thường. Token còn hạn, không cần xuất lại.
- Container `agent-task-fixture-postgres` đã biến mất giữa lượt (không còn trong `docker ps -a`); tôi tạo lại bằng đúng lệnh trong plan. Kiri không mở được cổng mới 127.0.0.1:55437 ra host (không có listener trên Windows, thử cả cổng 55438 với container khác), nên pytest trên host skip hết ca DB. Cách đã dùng để chạy các ca DB thật: container tạm `p16-pg` (postgres lắng nghe cổng 55437) + container `p16-pytest` (image `auto-at-ui-control-plane`, chia sẻ network namespace của `p16-pg`, repo chép vào `/tmp/repo`, `uv sync --frozen --group dev` không cài `basedpyright`). Cả hai đã `docker rm -f`. `agent-task-fixture-postgres` tạo lại vẫn chạy (không dùng được từ host; phiên chính có thể xoá/ tạo lại sau khi Kiri forward cổng).
- Phần còn lại trên stack do tôi tạo và để lại: 2 project (`Task UI e2e`, `Task UI e2e password label`) trong `demo-tenant`; 12 phiên, 6 draft đã duyệt (+ run), 7 run từ `POST /runs` lỗi/kẹt (F1). Cờ `vision_owned_test_target` của "Task UI fixture" không bị đụng (true từ đầu đến cuối); cờ của project `Task UI e2e` tắt rồi bật lại ngay ở ca (g) (xác nhận `true`). Container `auto-at-ui-task-target-e2e` đã xoá.

## Bảng tiêu chí

| # | Tiêu chí | Kết quả | Bằng chứng |
|---|---|---|---|
| 1 | 3 task: phiên `achieved` → draft → B duyệt → run `passed` | MỘT PHẦN: `login-success` passed, `search-results` passed (nhưng rỗng, F4), `todo-add` FAILED (F2) | bảng dưới |
| 2 | chạy lại ≥ 5 lần sau reset, passed ≥ 90% | `login-success` 5/5 (100%), `search-results` 5/5 (100%, vacuous), `todo-add` 0/5 (0%) | `summary.json`; chạy lại qua worker `/execute` (F1) |
| 3 | ca âm a–j | a, b, c, d, e, f, g, h, j đúng; i khác dạng | bảng dưới |
| 4 | quét nơi lưu giá trị | KHÔNG đạt: giá trị ngoài danh sách khai báo (F3 + văn bản tự do của phiên) | mục "Quét" |
| 4b | form hiện độ dài | đạt (qua API; dashboard là image cũ) | `inputs`: login `[4, 8]`, todo `[12]`, search `[4]`; flag tắt: `owned_test_target=false`, `type_steps=[]` |
| 5 | hai actor thật | đạt | requester `task-e2e-requester` (contributor), reviewer `task-e2e-reviewer` (reviewer), cùng `demo-tenant`; `draft.provenance.requested_by` khác `generated_test_decisions.decided_by` |
| 6 | báo cáo chạy | xem mục "Số liệu" | |
| 7 | test tự động | đạt | mục "Kiểm thử" |
| 8 | graph | đạt (`hgraph check` exit 0); `--changed` exit 1 là false positive đã giải thích | mục "GRAPH_UPDATE" |

### Tiêu chí 1: ID (giá trị che)

| Task | Phiên | Draft | Test case | Run đầu | Trạng thái run đầu | Ứng viên | Lượt model (số dòng `visual_agent_steps`) |
|---|---|---|---|---|---|---:|---:|
| login-success | `5ca34aaa-20e4-4570-9d06-e1b09394b5c3` | `3427df9f-f928-45a8-ac92-02b2b925df5c` (yêu cầu `632ce1dc-e268-405a-b1e4-8e5fa3b5b0cc`) | `generated-3427df9f-…` | `cb29617d-e12c-4302-9f55-c8b7c666d8e1` | passed | 3 | 2 |
| todo-add | `3de9c4df-ac19-46af-8b3d-9391003706d4` | `0d912b5f-8e02-4327-b14c-c2dc26b9b385` (`10d8379d-086d-4ffb-a5ca-260fa7c45f7a`) | `generated-0d912b5f-…` | `43a6a903-966e-445d-9f3c-df0f59aa7aaa` | failed | 4 | 2 |
| search-results | `e93d3cbb-74b4-4afb-943f-5d975ed09f8e` (phiên thử 1 `0ba44bc3-f8d5-48d0-afe2-d23054d5a49a`, cũng 0 ứng viên) | `0e4faff0-20d1-4793-bbe8-5cb479e74b97` (`2638993e-21c0-4df2-bdcb-0553032ce218`) | `generated-0e4faff0-…` | `f18590f5-79c9-4c9d-a2f4-1a42df447670` | passed (không assert kết quả) | 0 | 2 |

Source: giá trị `demo` / `Demo1234` (login), `Viết báo cáo` (todo), `balo` (search) nằm trong `generated_test_drafts.playwright_test_source` theo thiết kế (che ở đây). Run đầu của `todo-add` chạy khi fixture còn dữ liệu của phiên trước (chưa reset: tôi chưa reset trước lúc duyệt ở lượt đầu; script đã sửa để reset ngay trước khi duyệt). Lần chạy lại sau reset vẫn fail cùng lỗi, nên F2 độc lập với việc đó.

Lần chạy lại (qua worker `/execute`, request lưu của run đầu, `POST /__reset` trước mỗi lần): login `1d4b9d03`, `8e26ca7e`, `4fd376dc`, `340035ce`, `90ddc0bd` đều passed; todo `3ce6472c`, `c3494450`, `1182723d`, `513fe86e`, `08ccf975` đều failed; search `48c3cda2`, `84d9c21a`, `961808f2`, `936edad6`, `942b1d3f` đều passed.

### Tiêu chí 3: ca âm

| Ca | Kết quả mong đợi | Thực tế | Bằng chứng |
|---|---|---|---|
| a | `/broken` → không draft, `assessment_not_achieved` | đúng, cả `broken-save` (`79820d57`) và `broken-counter` (`a482de23`), phiên `not_achieved` | HTTP 409 `assessment_not_achieved`, 0 draft mới |
| b | fixture đổi chữ sau khi duyệt → run `failed` | đúng: test login đã duyệt (`e2e-1`, run đầu `51c01513` passed) → `POST /__mode?broken=1` (lời chào "Xin chào" → "Chào mừng trở lại") → chạy lại `705cdbe3` = `failed`; lỗi `getByText('Xin chào, demo')` không thấy (đọc từ `playwright-output` của run `27af7dc6`) | `events.jsonl` `kind: b` |
| c | không nhất quán → `assessment_inconsistent` | đúng: nhóm 4 phiên (3 `achieved`, 1 `not_achieved` do chạy trên fixture đã đổi chữ), agreement 0,75 < 0,9; kèm báo cáo | `c_report` |
| d | cùng người yêu cầu và duyệt → từ chối | đúng: 409 `reviewer_must_differ_from_requester` (actor có vai `contributor,reviewer`) | |
| e | contributor duyệt → từ chối | đúng: 404 (không lộ lý do); draft vẫn `pending_review` | |
| f | thiếu xác nhận tài khoản dùng một lần | đúng: 409 `disposable_credentials_ack_required`; draft vẫn `pending_review`, không run | |
| g | project không bật cờ + bước `type` | đúng: 409 `input_value_not_allowed`; `GET .../inputs` khi cờ tắt: `owned_test_target=false`, không có độ dài | project `Task UI e2e` (cờ tắt rồi bật lại ngay) |
| h | bằng chứng hết hạn | đúng: `DELETE .../operation-frames` (204) rồi 409 `evidence_expired` | |
| i | ô nhãn "Password" → `locator_unavailable` | KHÁC DẠNG: phiên (`446be281`, fixture đổi nhãn thành "Password") kết thúc `blocked` ngay ở agent (không có bước `type`), nên yêu cầu draft trả 409 `assessment_not_achieved`, không phải `locator_unavailable`. Kết quả an toàn (không draft) nhưng mã khác. Ánh xạ `redacted` → `locator_unavailable` chỉ được chứng minh ở test DB (`test_i_...`) | `events.jsonl` `check case i ok=false` |
| j | `revised-draft` và sửa preflight của test có giá trị → `credentials_in_source` | đúng: run thật `27af7dc6` (đã duyệt khi fixture đang bị đổi chữ → `failed`) → `POST /runs/{id}/revised-draft` 409 `credentials_in_source`; preflight lỗi: ca DB (`test_j_a_failed_preflight...`) 409 `credentials_in_source`, 0 `generation_requests` mới | |

### Quét nơi lưu giá trị (tiêu chí 4)

Lệnh: mỗi giá trị (cả dạng thô, dạng thoát ASCII JSON và JSON-trong-JSON) `docker exec -i auto-at-ui-postgres-1 psql -U auto_at -d auto_at -At -F '|' -f -` với, cho từng bảng trong 30 bảng public (mọi bảng trừ `alembic_version`):
`SELECT '<bảng>', j.key FROM <bảng> x, json_each_text(row_to_json(x)) j WHERE position($q$<giá trị>$q$ IN j.value) > 0`. Giá trị marker `ZQ4471-todo1` (12 ký tự, chỉ do người yêu cầu nhập lúc xin draft; `marker-todo`, draft `a05d1184`, run `b9931cb2`).

| Giá trị | Bảng.cột có giá trị | Ngoài danh sách khai báo? |
|---|---|---|
| marker (12 ký tự) | `generated_test_drafts.playwright_test_source`, `test_cases.specification`, `test_runs.request`, `outbox_events.payload` | KHÔNG (đúng danh sách; DB phiên, `visual_agent_steps`, `audit_events`, `generation_requests` sạch) |
| `Demo1234` (login, có trong câu task) | bốn nơi trên + `visual_exploration_sessions.task_assessment`, `visual_agent_steps.memory`, `visual_agent_steps.evaluation_previous_goal` | CÓ: văn bản tự do model viết lại giá trị trong câu task |
| `Viết báo cáo` (todo, có trong câu task) | bốn nơi trên + `task_assessment`, `visual_agent_steps.memory`, `.evaluation_previous_goal`, `.next_goal` | CÓ (như trên) |
| `balo` (search, có trong câu task) | bốn nơi trên + `task_assessment`, `visual_agent_steps.memory`, `.evaluation_previous_goal`, `.next_goal` | CÓ (như trên) |

Giải thích: `encrypted_task_intent` đã mã hoá, nhưng `task_assessment` và `visual_agent_steps` chứa chữ do model viết, mà model chép giá trị từ câu task của tác giả. Khi người yêu cầu nhập đúng giá trị đó (tài khoản demo, từ khoá), giá trị có ở DB phiên. Đây đúng là ghi chú "redaction theo mẫu không biết giá trị đã gõ" ở graph `agent-task-draft`; tiêu chí 4 ("vắng ở DB phiên") không đạt khi giá trị có trong câu task. Giá trị không có trong câu task (marker) thì vắng. Quyết định thuộc PM.

Log: `docker logs --since 3h` của `control-plane`, `temporal-worker`, `playwright-worker`, `claude-bridge`: 0 lần xuất hiện cho cả bốn giá trị.

Artifact (run đầu của từng test; tải qua `GET /runs/{id}/artifacts/{artifact_id}`, giải nén trace, tìm byte `grep -rlaF`-tương đương; `scan_artifacts` trong `events.jsonl`):

| Run | Có giá trị trong | Không mong đợi theo spike phase 07 |
|---|---|---|
| login (passed) | `0-trace.trace`, `test.trace`, `resources/src@*.txt` | `0-trace.network`, `resources/<sha1>.dat` (thân form) |
| todo (failed) | `0-trace.trace`, `test.trace`, `resources/src@*.txt`, `resources/*.html` (DOM), và `playwright-output` (run fail, đúng "nơi 10") | `0-trace.network` |
| search (passed) | `0-trace.trace`, `test.trace`, `resources/src@*.txt`, `resources/*.html` | `0-trace.network` |
| marker (failed) | `0-trace.trace`, `test.trace`, `resources/src@*.txt`, `resources/*.html` | `0-trace.network`, `resources/<sha1>.dat`; `playwright-output` KHÔNG có |

`0-trace.stacks`: 0 lần. `0-trace.network` chứa `"postData":{"params":[{"name":"text","value":"<marker>"}]}` (đọc bằng `grep -a -o`). Screenshot `playwright-3`: ô todo hiện nguyên chữ marker (`.pytest-artifacts/task-draft-e2e/r1/artifacts/marker-todo.png`), trang login sau đăng nhập chỉ hiện "Xin chào, demo" (không thấy mật khẩu). Không quét: workflow history Temporal (nơi 5 theo ADR, 24 giờ), Loki/fluent-bit.

## Số liệu (tiêu chí 6)

- HEAD `d7d2b06` (+ thay đổi chưa commit), prompt `agent-loop-v4`, model `claude_cli / claude-opus-5-5`, worker 2 GiB.
- Số phiên: 12 (11 trong `state.json` + 1 phiên thử `search-results` đầu). Phiên kỳ vọng `achieved`: 8/8 `achieved` (login ×3 trên hai fixture, todo ×2, search ×2, e2e) và 1 `blocked` ở trang nhãn "Password" (ca i); ca âm `not_achieved`: 3/3.
- `achieved` có ứng viên assertion: 6/8 = 75% (hai phiên `search-results` 0 ứng viên).
- Draft tạo được trên phiên `achieved` được yêu cầu: 6/6 (login, todo, search, marker, e2e-1, e2e-2). Phiên `e2e-0` cố ý bị chặn bởi ca g/c/h.
- Run đầu `passed`: 3/6 (login, search, e2e-1); `failed`: todo, marker (F2), e2e-2 (cố ý, fixture đổi chữ). Chỉ tính run trên fixture lành: 3/5 = 60%, 1 trong 3 là vacuous (F4).
- Chạy lại sau reset: 15 lần: login 5/5, search 5/5, todo 0/5 → 10/15 = 66,7%.
- Lỗi chưa giải thích: không có; nguyên nhân mọi `failed`/`errored` ở trên đã xác định (F1, F2, ca b/j cố ý). Mỗi phiên ~2 dòng `visual_agent_steps`, 26-36 giây.
- Chỉ đo trên fixture đơn giản, một model; không suy ra cho FE thật (phase 05).

## Kiểm thử (output thật)

```
$ uv run ruff check .
All checks passed!
```

Container tạm (có PostgreSQL fixture), `CODEX_BRIDGE_ENABLED=false`, `-p no:cacheprovider`:
```
# phase 08-15b + phase 12 + 16 (20 file: agent_task_*, qa_p08..p15b, qa_phase14, generation_policy_audit, reporting_event_processor, task_stability, vision_verified_text)
822 passed, 4 skipped, 2 xfailed, 20 warnings in 232.07s (0:03:52)
# 4 skip: 3 cần `node` (không có trong container), 1 "PM draft not present" (file plan/ không chép)
# phase 02-10 agent loop (task_assessment, agent_loop, agent_loop_qa, evidence_flags, safety, engine_selection)
344 passed, 6 warnings in 144.81s (0:02:24)
# file mới riêng
28 passed (tests/test_agent_task_draft_e2e.py)
```
Host (Windows, có `node`; ca DB skip vì không tới được 127.0.0.1:55437):
```
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_renderer.py tests/test_qa_p11_agent_task_renderer.py tests/test_qa_p13_review_guards.py tests/test_task_stability.py -q --basetemp=.pytest-artifacts/tmp-p16 -p no:cacheprovider
214 passed, 19 skipped, 1 xfailed, 6 warnings in 49.56s
```
(19 skip = ca DB, đã chạy ở container; 3 ca cần `node` của renderer chạy ở host: pass.)
```
$ cd apps/dashboard && npm.cmd run typecheck && npm.cmd test
tsc --noEmit  (không lỗi)
ℹ tests 80 / pass 80 / fail 0
```
Bộ Python đầy đủ không chạy (không bắt buộc). Không chạy lại `workers/playwright` (không đụng).

## GRAPH_UPDATE
- graph đã cập nhật: `agent-task-draft` (đoạn "End-to-end (phase 16)", mục đầu, `sync --apply`), `task-ui-stability` (đoạn "Đo end-to-end", mục "Chạm vào đây"), `vision-agent-loop` (mục "Chạm vào đây", `sync --apply`)
- file mới đã đưa vào graph: `tests/test_agent_task_draft_e2e.py` → `agent-task-draft`; `scripts/run_agent_task_draft_e2e.py` → `task-ui-stability`. Mọi file mới của phase 08-15b đã có trong `agent-task-draft`, `vision-dashboard` (phase 15) hoặc `vision-exploration` (phase 12).
- `hgraph check`: `hgraph check — 8 graph, 559 file source` / `✔ Không có vấn đề.` (exit 0).
- `hgraph check --changed`: exit 1, `File vừa đổi: 70`, `✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào` liệt kê các đường dẫn có tiền tố `auto-at-ui/` (vd `auto-at-ui/benchmark/task_ui/stability.py`, `auto-at-ui/apps/control-plane/api/v1/routes/runs.py`) dù `hgraph which benchmark/task_ui/stability.py` → `task-ui-stability` và `runs.py` → `agent-task-draft`. Đây là false positive của công cụ (git root nằm ở thư mục cha nên đường dẫn đổi mang tiền tố, không khớp index) cho file tracked chưa commit; file mới của tôi không có trong danh sách. Toàn văn ở `.pytest-artifacts/task-draft-e2e/r1/hgraph-check.txt`.

## ESCALATE

```
ESCALATE
- vì sao: tỉ lệ pass của test đã duyệt cho todo-add là 0/6 (< 90%) do F2; giá trị mẫu xuất hiện ngoài danh sách khai báo (F3: 0-trace.network + resources/*.dat; văn bản tự do của phiên khi giá trị có trong câu task); F1 chặn đường chạy lại qua API
- cần quyết định: (1) sửa F2 ở phase nào (renderer chỉ assert chữ thấy sau thao tác cuối, hay phase 10 gắn nhãn trước/sau); (2) chấp nhận hay chặn việc giá trị nằm trong network trace và trong chữ tự do của phiên (ADR-047 nơi 9, Q11; cập nhật danh sách khai báo hoặc đổi ArtifactPolicy/redaction); (3) F1: ai sửa `routes/runs.py:268` / `contract.ts:85`; (4) ca i: chấp nhận `assessment_not_achieved` (Q4 chặn ở agent) hay cần fixture khác để đo `locator_unavailable` thật
- bằng chứng: các bảng trên; dữ liệu `.pytest-artifacts/task-draft-e2e/r1/`
```
