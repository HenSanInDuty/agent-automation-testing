STATUS: DONE

# Phase 07 — spike kiểm chứng giả định ADR-047 (runner r1)

```
CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (đã đọc; spike không đổi code, chỉ script trong .pytest-artifacts/phase-07/)
- graphs: vision-agent-loop, vision-exploration (đã đọc); `hgraph brief` đã chạy cho vision_handoff.py + vision_agent_loop.py (cuối phiên; chỉ chạy cho 2 file này,
  `vision_handoff.py` chưa thuộc graph nào)
- blast radius: 21 file bị phụ thuộc (depth 2) theo hgraph, nhưng không áp dụng vì không sửa file nào
```

Không có kết luận nào làm SAI thiết kế ADR-047. Có 3 điểm phase sau phải chú ý (mục "Tác động lên phase 08-16"), trong đó
phát hiện mới nhất: artifact `file://` hết hạn không bị xoá trên stack cục bộ (mục 4c).

Dữ liệu: 50 phiên agent-loop của r4 (`.pytest-artifacts/task-stability/r4/runs.jsonl`, tenant `demo-tenant`), chỉ SELECT qua
`docker exec auto-at-ui-postgres-1 psql -U auto_at -d auto_at`. Không chạy phiên mới. Mở rộng thêm 106 phiên agent-loop có
operation trong DB cho mục 6. Script: `.pytest-artifacts/phase-07/spike_handoff.py` (gọi thật `build_vision_handoff` với
`VisualOperation`/`VisualLocatorEvidence` dựng từ payload đã SELECT), `summarize.py`. Đầu ra: `summary126.txt`, `item126.json`,
`all.json`.

## 1. Handoff cây so với chuỗi agent

**Trả lời: ĐÚNG như giả thuyết. Mỗi action thành một nhánh rời `navigate -> action`, mất các bước trước; không phiên
nhiều action nào có nhánh chứa đủ chuỗi.**

Chạy `PYTHONPATH="apps/control-plane;packages/contracts/src" uv run python .pytest-artifacts/phase-07/spike_handoff.py ...` (50 phiên r4, 0 lỗi dựng handoff).

- `login-success` run 1 (`247d99b1`): operation = [1 setup navigate, 2 explore type, 3 explore type, 4 explore click], cả ba
  explore có cùng cha (operation 1). Handoff ra 3 nhánh:
  `{blocked, input_binding_required, steps [[1,navigate],[2,type]]}`, `{blocked, input_binding_required, [[1,navigate],[3,type]]}`,
  `{ready, None, [[1,navigate],[4,click]]}`. Nhánh `ready` là bước "Đăng nhập" bấm mà không có hai bước gõ trước; chuỗi
  đăng nhập (type, type, click) không có trong nhánh nào.
- `todo-add` run 1: 2 nhánh `[navigate,type]` (blocked) và `[navigate,click]` (ready). `search-results` run 1: như `todo-add`.
- Tổng hợp 15 phiên của 3 task: (số explore op, số nhánh) = (2,2) x9, (3,3) x5, (5,5) x1; luôn bằng số action. 38 nhánh, độ
  dài mọi nhánh đúng 2. Trạng thái: 21 `blocked/input_binding_required`, 17 `ready`. Số phiên có nhánh chứa toàn bộ explore op: 0/15.
- Cả 50 phiên: 123 nhánh, 100% độ dài 2; 82 `ready`, 41 `blocked/input_binding_required`; chỉ 5 phiên (đều 1 action) có nhánh
  chứa mọi action. Trên 106 phiên agent-loop có operation: 93 phiên có > 1 nhánh; nhánh `blocked/action_failed`: 12.
- Hệ quả ADR: quyết định 1 (hàm dựng tuyến tính mới, không sửa `build_vision_handoff`) là đúng; dùng lại handoff thì mất các bước.
  Hơn nữa nhánh `ready` hiện chỉ là một cú bấm lẻ: vô nghĩa cho "đăng nhập thành công".

## 2. Locator của bước `type` và `click`

**Trả lời: có locator `verified` cho MỌI ô nhập và nút của 3 task; strategy luôn `role`; không có bước nào bị `ephemeral_locator`.**

- 15 phiên của 3 task: mọi op `type`/`click` có `loc_status=verified`, `strategy=role`, `reason=None`. Tên (value) ổn định giữa các lần chạy:
  `login-success` type "Tên đăng nhập" x5, type "Mật khẩu" x5, click "Đăng nhập" x5; `todo-add` type "Việc mới" x5, click "Thêm" x5;
  `search-results` type "Từ khoá" x6, click "Tìm" x6 (6 vì run có thêm một lần gõ/bấm lặp).
- SELECT trên `visual_locator_evidence` cho 15 phiên: `role|button|[]|verified|16`, `role|textbox|[]|verified|21` (scope rỗng).
- `dom_path` = 0 trong 50 phiên (toàn DB agent-loop: 260 `role`, 5 op không có locator, 0 `dom_path`), nên `ephemeral_locator` không xuất hiện.
- Dựng handoff không sinh `locator_unavailable`/`ephemeral_locator` nào (xem bảng lý do ở mục 1).
- Giới hạn của phép đo: fixture dùng nhãn tiếng Việt ("Mật khẩu"), nhãn này qua `validate_locator_value` và vẫn `verified`. Trường hợp nhãn tiếng Anh
  "Password" (ADR Q4: bị chặn) KHÔNG kiểm được ở đây vì fixture không có; vẫn chờ phase 05 trên FE thật.
- Locator `role` + tên đủ để renderer dựng `getByRole('textbox', {name})` và `fill`.

## 3. Giá trị gõ có lọt vào artifact của run không

**Trả lời: CÓ. Giá trị `fill` nằm nguyên văn trong trace zip (mọi test, kể cả khi pass); nằm trong `playwright-output` khi test fail và dòng `fill` nằm
trong khung mã ±2 dòng quanh dòng lỗi; video/screenshot hiển thị giá trị ở ô không phải mật khẩu.**

Cách làm: spec mẫu `.pytest-artifacts/phase-07/pw-ws/generated.spec.ts` (trang `data:`), config giống `execute.ts:259-263`
(`trace/video/screenshot: 'on'`, `serviceWorkers: 'block'`), chạy `node node_modules/@playwright/test/cli.js test --config=playwright.config.ts --reporter=line`
(Playwright 1.50.1 trong `workers/playwright`, `HOME` đặt về workspace, junction `node_modules` giống worker). Hai test: pass (fill
`SPIKE-VALUE-7f3a91` vào ô tên, `SPIKE-PASS-7f3a91` vào ô mật khẩu) và fail (fill ô tên rồi expect sai). Giải nén hai `trace.zip` rồi `grep -rlaF`.

- Trace (cả pass và fail): `0-trace.trace` và `test.trace` chứa giá trị. Ví dụ trích `0-trace.trace` (test pass):
  `"fill","params":{"selector":"internal:label=\"Mat khau\"i","strict":true,"value":"SPIKE-PASS-7f3a91"}`; và snapshot DOM chứa
  `"INPUT",{"__playwright_value_":"SPIKE-PASS-7f3a91",...}` — giá trị ô mật khẩu cũng nằm trong snapshot DOM. `resources/src@<hash>.txt`
  (bản sao source của spec) chứa cả hai giá trị. `0-trace.network` và `0-trace.stacks`: 0 lần xuất hiện.
- Output `line` reporter (`pw-output.txt`): test pass: không có giá trị (stdout chỉ có tiến trình). Test fail: có đúng 1 lần, dòng 20 của khung mã:
  `20 |   await page.getByLabel('Ten dang nhap').fill('SPIKE-VALUE-7f3a91');` (khung mã in 3 dòng quanh dòng lỗi, nên giá trị chỉ lọt khi
  dòng `fill` nằm gần dòng lỗi; `SPIKE-PASS-7f3a91` không lọt vì ở test fail không có fill mật khẩu và ở test pass không có khung mã).
- Screenshot `test-finished-1.png`: ô tên hiện nguyên chữ `SPIKE-VALUE-7f3a91`, ô mật khẩu hiện chấm (độ dài 17 ký tự lộ). Video webm: pixel, không grep
  được (không kiểm bằng chuỗi; theo screenshot cùng engine, giá trị ô thường hiển thị).
- Kết luận ADR: nơi 9 "đã kiểm chứng: ĐÚNG" (giá trị literal nằm trong trace). Nơi 10 "đã kiểm chứng: ĐÚNG ở điều kiện khi test fail với `fill` gần dòng lỗi" — kích hoạt mặc định
  ADR đã chọn: phase 13 phải loại excerpt `playwright-output` (và nên xét luôn `worker-result`, chưa đo) khỏi evidence gửi model
  (`agents/shared/evidence.py:24,70-90`, `REPORT_TEXTUAL_KINDS`). `redact_value` theo mẫu không biết giá trị literal nên không bắt được.
  Trace/video/screenshot không vào excerpt (không phải loại chữ trong `REPORT_TEXTUAL_KINDS`) nhưng được lưu `retain_days`=30 và hiển thị cho người xem artifact.

## 4. Retention thật

**(a) Không có mã xoá hàng `outbox_events` đã publish; DB thật giữ lại vô thời hạn. (b) Retention namespace Temporal cục bộ = 24 giờ. (c) Có job xoá artifact hết hạn, nhưng trên stack cục bộ nó
đang thất bại mỗi giờ và 12 artifact hết hạn vẫn còn: chưa chứng minh được là "có thực sự xoá".**

- 4a. Grep toàn repo (`.py/.sql/.yml/.ts/.sh/.md`, bỏ node_modules/.venv/plan): chỉ có `delete(OutboxEventModel)` ở `tests/test_run_routes.py:120` (dọn test). Không có DELETE nào cho outbox trong `apps/`,
  `packages/`, migration hay compose (các `.delete(` trong `apps` chỉ là artifact, debug evidence, replay/operation frame, auth). DB cục bộ: `select count(*), count(published_at), min(published_at) from outbox_events` =
  `275|275|2026-07-23 17:02:38`; có 7 hàng `test.run.requested.v1` đã publish hơn 30 ngày vẫn còn (tổng 275 hàng publish, tuổi lớn nhất 126 ngày). Nơi 4 "đã kiểm chứng: ĐÚNG, giữ lại".
- 4b. `docker-compose.yml:198-199`: `DEFAULT_NAMESPACE: auto-at-local`, `DEFAULT_NAMESPACE_RETENTION: 1d`. Server:
  `docker exec auto-at-ui-temporal-1 temporal operator namespace describe --namespace auto-at-local --address temporal:7233` -> `Config.WorkflowExecutionRetentionTtl 24h0m0s`, `HistoryArchivalState Disabled`.
  Giá trị tài khoản trong input workflow tồn tại ≤ 24 giờ sau khi workflow đóng (cục bộ); production chưa có (ADR-002 local Temporal không chọn retention production). Nơi 5 "đã kiểm chứng: ĐÚNG, 24h cục bộ".
- 4c. `ArtifactPolicy.retain_days` mặc định 30 (`contracts/execution.py:62`), `runners.py:144,236` đặt `retention_until = now + retain_days`. Job: `temporal_worker.py:106-132`
  (`expire_artifacts_forever`, mỗi `artifact_retention_cleanup_interval_seconds`=3600, `config.py:154`) gọi `ExpireArtifacts` (xoá byte trước, rồi metadata). Nhưng
  `docker logs auto-at-ui-temporal-worker-1` có `artifact.retention.failed` mỗi giờ (09:19, 10:19, 11:19 hôm nay), và
  `select left(uri,40), count(*), count(*) filter (where retention_until<now()) from artifacts group by 1` ->
  `s3://...|88|0` (chưa hết hạn), `file:///artifacts/3b6f99fa...|6|6`, `file:///artifacts/c37b05ec...|6|6`: 12 artifact `file://` hết hạn từ 2026-08-22 và 08-26 vẫn còn. Nguyên nhân
  chưa chẩn đoán (log không ghi ngoại lệ). Đã kiểm chứng: job có trong code, **không** quan sát được lần xoá thành công nào ở stack cục bộ. Với artifact `s3://` mới chưa có hàng nào hết hạn để kiểm.

## 5. Cần bảng lưu gói vết không?

**Trả lời: KHÔNG cần bảng (đúng quyết định 1 của ADR): các bảng nguồn không có TTL và không có mã nào xoá chúng.**

- Grep `VisualAgentStepModel|VisualOperationModel|VisualLocatorEvidenceModel` kèm `delete|expire|purge` trong `apps/`: không có kết quả. Grep `visual_agent_steps|visual_operations|visual_locator_evidence` kèm `delete|truncate|cascade`: không có.
  `tombstone_frame` (`repositories.py:1429-1440`) chỉ `update ... deleted_at` trên `visual_operation_frames`, không đụng operation/locator/step.
- Cột TTL duy nhất liên quan phiên: `visual_exploration_sessions.intent_retention_until` (60 ngày, `config.py:98`); sau mốc đó chỉ chữ task không đọc được (`vision_agent_loop.py:432-434`), step/op/locator vẫn còn.
  Hiện DB: 276 `visual_agent_steps` từ 2026-11-20, `intent_retention_until` sớm nhất 2027-01-19, chưa phiên nào quá hạn.
- Giới hạn: chưa có dữ liệu đủ tuổi để quan sát thực nghiệm (chỉ đọc code). Gói vết dùng operation, locator, step và `task_assessment`; không dùng frame (nên tombstone không ảnh hưởng). Cần bảng chỉ khi sau này thêm TTL cho 3 bảng đó
  hoặc muốn chữ task/gói vết sống lâu hơn 60 ngày.

## 6. `operation_ids` và `sequence` có tái dựng được chuỗi tuyến tính đầy đủ không

**Trả lời: CÓ cho mọi action đã thực thi (kể cả failed/rejected); KHÔNG cho action bị bỏ qua (không có operation id, chỉ có trong `actions` JSONB của step).**

- 106 phiên agent-loop có operation, 276 step: `order_match = True` 106/106 — nối `operation_ids` theo `step_index` rồi bỏ operation `setup` trùng thứ tự với sắp theo `visual_operations.sequence` (lọc các op có trong step). `step_ops_missing_in_ops`: 0.
- Op không nằm trong step nào: toàn bộ là op `setup` (100 phiên: 1 `navigate`; 3 phiên thêm `setup wait`; một vài phiên nhiều `setup wait`), và 1 ngoại lệ: phiên `685f76a7` có `explore click` (sequence 3) không thuộc step nào vì step 2 dừng `worker_result_mismatch` (n_actions=1, n_ops=0). Chuỗi tuyến tính của phiên lỗi như vậy không đầy đủ; phiên `completed`/`achieved` (điều kiện sinh draft theo ADR) không gặp trường hợp này trong 50 phiên r4.
- Step nhiều action: 101 step có > 1 action trong 106 phiên (39/111 trong 50 phiên r4); ví dụ `login-success` step 1 = [type, type, click] -> 3 operation id theo thứ tự; `n_actions` khác `n_ops` ở 10/111 step của r4 (40/276 toàn DB).
- Action trong step không có operation: `wait` bị bỏ lại sau khi dừng sớm (`stop_reason` `state_changed`/`url_change`): kết quả `result` rỗng, không có `operation_id`: 10 trong 111 step r4 (22 `wait`, 44 `click` ở toàn DB). Cần bỏ qua khi dựng chuỗi (đây là "skipped").
- Action thất bại/bị từ chối: có operation id và `status` `failed`/`rejected` (toàn DB: failed click 2, failed scroll 2, rejected click 4, rejected scroll 2, rejected wait 5), có trong `operation_ids` và trong bảng `visual_operations` nên thứ tự vẫn dựng được; bộ dựng phải từ chối phiên có op không `completed` (như `action_failed`).
- `wait completed` có operation id (11 trong 50 phiên r4): có thật trong chuỗi, bộ dựng phải xử lý (bỏ hoặc giữ).
- Cả 50 phiên r4 và toàn DB không có phiên nào mà thứ tự lệch giữa hai nguồn.

## Bảng tổng hợp giả định ADR-047

| Giả định (ADR-047) | Kết quả | Bằng chứng |
| --- | --- | --- |
| Mục "thiếu" điểm 2: handoff cây biến phiên agent thành nhánh rời `navigate -> action` | đã kiểm chứng: ĐÚNG | mục 1, 15/15 phiên, 0 phiên có nhánh đủ chuỗi |
| Điểm 3: mọi nhánh có `type` bị `input_binding_required` | đã kiểm chứng: ĐÚNG | mục 1: 21/38 nhánh `blocked/input_binding_required` |
| Điểm 6/Q2: locator `verified` tồn tại cho `type`/`click`; không bị `ephemeral_locator` | đã kiểm chứng: ĐÚNG (nhãn tiếng Việt); nhãn "Password" tiếng Anh: không kiểm được | mục 2 |
| Quyết định 1: không cần bảng gói vết | đã kiểm chứng: ĐÚNG (từ đọc code + DB; không có dữ liệu đủ tuổi) | mục 5 |
| Nơi 4: `outbox_events` không bị xoá | đã kiểm chứng: ĐÚNG | mục 4a |
| Nơi 5: history Temporal tồn tại bao lâu | đã kiểm chứng: 24h (cục bộ) | mục 4b |
| Nơi 9: giá trị `fill` có trong artifact run | đã kiểm chứng: ĐÚNG (trace, DOM snapshot, screenshot; output khi fail) | mục 3 |
| Nơi 10: excerpt `playwright-output` chứa giá trị | đã kiểm chứng: ĐÚNG có điều kiện (test fail, dòng `fill` trong khung mã) | mục 3 |
| `retain_days`=30 xoá artifact thật | không kiểm được: job có, thất bại cục bộ | mục 4c |
| Giả định 2 (thứ tự đúng nằm ở `operation_ids` + `sequence`) | đã kiểm chứng: ĐÚNG (106/106 phiên) | mục 6 |

## Tác động lên phase 08-16

Không ESCALATE: không có kết quả nào làm sai thiết kế.

- Phase 08 (gói vết): hàm dựng đi theo `step_index` -> `operation_ids`; phải (1) bỏ op `setup`, (2) xử lý `wait completed` và `wait`/`click` không có operation (skipped), (3) từ chối phiên có
  op `failed/rejected/unknown`, (4) từ chối phiên có step `worker_result_mismatch`. Không thêm bảng/migration.
- Phase 11 (renderer): locator `role` + tên đủ cho `textbox` và `button`; fixture luôn `verified`.
- Phase 13: phải loại excerpt `playwright-output` (và xem lại `worker-result`) của run có `contains_test_values` khỏi evidence gửi model; test dùng đúng cấu hình fail + `fill` gần dòng lỗi. Doc ADR-002 ghi thêm: giá trị
  còn trong trace/snapshot DOM/screenshot của artifact `retain_days`=30; thời gian lưu thực tế phụ thuộc job xoá artifact đang lỗi cục bộ (mục 4c) và history Temporal 24h cục bộ.
- Phase 16 (end-to-end): nên có ca quét artifact thật (trace) bằng giá trị mẫu để khẳng định tập nơi lưu cho AC3.
- Đề xuất cho PM (ngoài phạm vi phase này, không tự làm): điều tra vì sao `artifact.retention.failed` xảy ra mỗi giờ.

## Git

`git status --short` trước (`.pytest-artifacts/phase-07/git-status-before.txt`, 48 dòng) và sau (`git-status-after.txt`) giống hệt (`diff` exit 0); phase này không đổi source/test/migration/contract/ADR/plan/graph.
File mới: chỉ báo cáo này (+ `.log`), scratch ở `.pytest-artifacts/phase-07/` (gitignore).
Dọn dẹp: không tiến trình/trình duyệt nào còn lại (chạy Playwright kết thúc; junction `node_modules` trong workspace đã gỡ); stack có sẵn không bị đụng.

```
GRAPH_UPDATE
- graph đã cập nhật: không cần — phase spike, không thêm/xoá file nguồn, không đổi import
- file mới đã đưa vào graph: không
- hgraph check --changed: không chạy (không đổi file được graph theo dõi)
```
