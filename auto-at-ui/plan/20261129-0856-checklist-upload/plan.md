---
title: "Tải checklist lên, phân tích và chạy theo"
status: in_progress
created: 2026-11-29
slug: checklist-upload
auto_continue: false
progress_url: "https://claude.ai/artifact/N3HsKQpVpWb7LNJLoaAApT"
---

# Tải checklist lên, phân tích và chạy theo

Artifact phạm vi và luồng (user duyệt 2026-11-29): https://claude.ai/artifact/Nm9o6oo3ASNg8ZUNHztaXK
(file nguồn: `impact.html` cùng thư mục). Báo cáo khảo sát: `reports/survey/be-developer.md`, `reports/survey/fe-developer.md`.
Báo cáo soi plan: `reports/plan-review/leader.md`, `reports/plan-review/qa.md` (vòng 1 FAIL; plan này là bản đã sửa).

Mọi đường dẫn trong plan tính từ `auto-at-ui/`. Chạy lệnh và `hgraph` trong `auto-at-ui/`.

## Contract

**Outcome.** Người dùng tải file checklist (xlsx hoặc csv) lên một project, chọn sheet, map cột, nhập URL đích. Hệ thống
đọc các dòng kiểm; model phân loại mỗi dòng vào đúng một lớp: `check` (spec Playwright xác định), `agent` (task cho
`agent_loop`), `manual` (cần người hoặc Figma). Người duyệt xem, sửa, duyệt. Sau duyệt hệ thống chạy trên desktop
1280×720 và mobile 390×844, hiện kết quả theo dòng × viewport kèm bằng chứng, và cho tải file xlsx đã điền cột kết quả.

**Constraints.**
- Verdict chỉ từ run xác định; model chỉ đề xuất (ADR-001, ADR-002, ADR-047). Gợi ý của agent không phải verdict.
- Trước khi có quyết định duyệt khớp `plan_hash`: không run chấm điểm, không phiên agent, không `checklist_results`.
  **Run resolve** (chỉ đọc, không assertion chấm điểm) được phép chạy trước duyệt và được đánh dấu có cấu trúc:
  `test_cases.specification.purpose = "checklist_resolve"`; run chấm điểm có `purpose = "checklist_score"`.
- `TestExecutionRequest` / `TestExecutionResult` v1 giữ nguyên; kết quả từng test là khoá thêm trong `runner_metadata`.
- Đọc và ghi xlsx/csv bằng stdlib; không thêm dependency Python hay npm.
- File tải lên là dữ liệu không tin cậy: giới hạn kích thước, chặn zip bomb, macro, `DOCTYPE`; không tính công thức.
- mongchiton.vn là production: chỉ đọc, không submit, không bấm link rời host; tối đa 2 run đồng thời (giới hạn sẵn có
  của worker, `infrastructure/workflows/temporal_worker.py:176-182`) cộng tối đa một phiên agent.
- AGENTS.md: route chỉ gọi use case; `config.py` là nơi duy nhất đọc env; prompt chỉ ở `agents/prompts/` kèm README và
  version; contract chung ở `packages/contracts/`; Python dùng `uv`; mỗi thay đổi hành vi kèm test.
- Spec sinh ra chỉ gồm mẫu cố định của renderer cộng giá trị lấy từ trường có kiểu của `RowPlan` (`target.*`,
  `params.*`) đi qua hàm `literal`; tên test là `r{row_no}@{viewport}`; không `route.continue` (bỏ qua origin guard),
  không `test.skip` / `test.fixme` / `test.fail` / `test.only`.

**Non-goals.** So với Figma (dòng "đúng thiết kế" là `manual`); docx, pdf, markdown; runner API và kiểm dữ liệu theo CMS;
model tự sửa test; tự duyệt; biến gợi ý của agent thành verdict (đường ADR-047 có sẵn, không nối ở plan này); agent
trên viewport mobile; hạn giữ file và job tự xoá (file gốc giữ tới khi xoá tay); quyền RBAC mới; phân trang hay ảo hoá
bảng; nâng trần thời gian của worker; triage và báo cáo bằng model cho run của checklist.

**Acceptance criteria.**
1. **Đọc file.** Một workbook tổng hợp dựng trong test (196 dòng kiểm, đúng 35 dòng nhận cột nội dung từ ô gộp dọc,
   1000 hàng trống ở cuối) ra đúng 196 dòng, giữ `row_no` gốc; 35 dòng đó có nội dung đúng giá trị ô gộp; dòng trống
   ngoài vùng gộp không bị điền. Với file thật (khi có `CHECKLIST_SAMPLE_XLSX`): sheet Home ra 196 dòng; báo cáo nêu ca
   này chạy thật hay bị bỏ qua. Mỗi file macro / zip bomb (tỉ lệ nén trên 100:1) / trên 500 entry / có `<!DOCTYPE` hoặc
   `<!ENTITY` ở bất kỳ entry XML nào kể cả mã hoá UTF-16 / trên 5 MB / không phải zip hoặc csv bị từ chối với
   `reject_reason` xác định, và không dòng nào được ghi vào DB.
2. **Phân tích.** Mỗi dòng nhận đúng một `row_class`. Output sai schema, thiếu hoặc trùng `row_no` bị từ chối và thử lại
   một lần; vẫn sai thì cả lô thành `manual` với `manual_reason = analysis_failed`. Dòng có `confidence` dưới
   `checklist_min_confidence` (0,6), hoặc `agent_task` chứa từ khoá thay đổi dữ liệu, là `manual`, không bao giờ
   `check` hay `agent`. Bytes gửi tới model chỉ chứa năm cột trang / khu vực / item / nội dung / nhãn trong khối
   untrusted; không chứa cột ghi chú, giá trị cột kết quả, tên file, URL đích. Thiếu bất kỳ điều kiện consent nào thì
   4xx với mã riêng cho từng điều kiện và không ghi job.
3. **Cổng duyệt.** Trước khi có quyết định `approved` khớp `plan_hash` hiện tại: số `test_runs` thuộc checklist có
   `purpose` khác `checklist_resolve` bằng 0, số `visual_exploration_sessions` bằng 0, số `checklist_results` bằng 0.
   Run resolve không chứa assertion chấm điểm và không bao giờ ghi `checklist_results`. Sửa dòng hoặc đổi URL đích sau
   duyệt làm `plan_hash` đổi và `POST /runs` trả 409 tới khi resolve và duyệt lại. Người duyệt phải khác người tải
   lên, người tạo checklist, người yêu cầu phân tích và mọi người đã sửa dòng (409 `reviewer_is_author`); thiếu
   `DECIDE_PROPOSAL` là 404.
4. **Spec sinh ra.** Marker đặt ở bốn ô item / nội dung / nhãn / ghi chú không bao giờ xuất hiện trong source trừ khi
   nó nằm trong một trường có kiểu của `RowPlan` và đã qua `literal`. Mọi spec của mọi `check_kind` qua cả
   `validate_playwright_test_source` (Python) và `assertAllowedGeneratedSource` (worker, chạy trên kho spec mẫu do
   renderer xuất ra); không chứa `route.continue`, `test.skip`, `test.fixme`, `test.fail`, `test.only`.
5. **Kết quả theo dòng.** Mọi dòng `check` có đúng một kết quả cho từng viewport thuộc {`pass`, `fail`, `error`, `na`,
   `manual`, `not_run`}. `pass` chỉ khi test `r{row_no}@{viewport}` có trạng thái `passed`, không flaky, có đúng một
   bản ghi, thuộc run đã kết thúc không `errored`, và mang annotation `AUTOAT_ASSERTED`. Lô thiếu `tests`, thiếu một
   test, trùng tên test, `skipped`, `interrupted`, hoặc run `errored` / quá hạn thì dòng liên quan là `error`. Mọi
   `pass` và `fail` có `run_id` và `test_name` khác null.
6. **Không đạt nhầm, không lỗi nhầm.** Trên `/checklist-broken`, theo bảng oracle `checklist-oracle.json` của fixture
   (mỗi dòng: lỗi cố ý, mong đợi desktop, mong đợi mobile; hover × mobile là `na`): dòng có lỗi cố ý ra `fail` ở viewport
   áp dụng, dòng đúng ra `pass`, dòng khớp 2 phần tử ra `error`, dòng không thấy phần tử ra `error`, dòng có phần tử
   xuất hiện sau 500 ms ra `pass`. Trên `/checklist` mọi ô không `na` và không thuộc dòng đối chứng (`control` trong oracle: dòng khớp 2 phần tử, dòng không thấy phần tử) ra `pass`; dòng đối chứng ra đúng kết quả oracle (sửa chữ 2026-11-29, user duyệt). Lệch oracle ở bất kỳ ô nào là FAIL.
7. **Dòng agent.** Chỉ desktop (mobile là `manual`); `status = agent_advisory` với mọi `task_assessment.status`, không
   bao giờ `pass` hay `fail`; không được cộng vào số dòng đạt ở `GET /results`, dashboard hay bản xuất. Không có hai
   phiên của cùng checklist chạy cùng lúc (đo bằng thời điểm operation đầu và cuối của từng phiên).
8. **Xuất xlsx.** Bản xuất có cùng danh sách và thứ tự entry; mọi entry trừ XML của sheet đích giống byte với bản gốc
   sau giải nén; trong XML của sheet đích, sau khi loại các `<c>` ở hai cột kết quả của dòng kiểm, phần còn lại giống
   byte; các ô đó giữ thuộc tính `s` và có nội dung là đúng một trong sáu chuỗi cố định. XML hợp lệ, ô trong hàng theo
   cột tăng dần. Mở bằng LibreOffice hoặc Excel không báo sửa lỗi (kiểm tay, ghi tên người kiểm; nếu có LibreOffice
   headless thì thêm `--convert-to csv` thành công).
9. **Dashboard.** Ở 1280×720 và 390×844, mỗi bước (danh sách rỗng, hộp thoại tải lên, map cột, bảng 196 dòng, hộp
   duyệt, ma trận kết quả) có `document.documentElement.scrollWidth` không vượt bề rộng viewport; mỗi trạng thái đang
   tải, lỗi (404, 409, 413, 5xx), rỗng, không quyền có nội dung chữ. Spec UI của phase 4 và phase 8 chạy với số test
   bị bỏ qua bằng 0.
10. **Chạy thật.** Trên mongchiton.vn: mọi run ghi `blocked_external_origins`; 0 request tới host ngoài allowlist được
    cho qua (origin guard); spec chấm điểm không chứa lệnh gửi form hay bấm (`click`, `fill`, `press`) trừ `hover`.
    Kiểm tay 20 dòng `pass` chọn ngẫu nhiên (ghi hạt giống) và mọi dòng `fail`: 0 `pass` sai; số `fail` sai và `error`
    nhầm được báo kèm ảnh. Kế hoạch đã duyệt (`RowPlan` JSON, `plan_hash`, `prompt_version`, model, SHA git) được lưu để
    chạy lại không cần gọi model.
11. **Cổng chất lượng.** `uv run ruff check .` không thêm lỗi mới so với HEAD (lỗi sẵn có ở
    `benchmark/vision/accuracy/run.py:292` được liệt kê); `uv run pytest --basetemp=.pytest-artifacts/tmp-s1` xanh (test
    chập chờn chạy lại và ghi rõ); test, typecheck, lint của dashboard xanh; spec worker liên quan chạy với số bỏ qua
    bằng 0; hai graph `checklist-upload` và `checklist-dashboard` tồn tại và `hgraph check` không báo lệch cho chúng.

## Quyết định user đã chốt (2026-11-29)

| Việc | Quyết định |
| --- | --- |
| Thực thi | Lai: `check` + `agent` + `manual` |
| Phân tích | Model + người duyệt; provider là `claude_cli` qua bridge Claude |
| Điều kiện engine (2026-11-29, phase 3) | Bỏ `bridge_engine_not_claude`: `control-plane`/`temporal-worker` giữ `CODEX_BRIDGE_ENGINE=codex` (không tắt sinh nháp Codex); kiểm Claude bằng readiness của bridge (`provider == "claude_cli"`, mã `bridge_offline`). Ghi vào ADR-049 ở phase 5 |
| Confidence với dòng người sửa (2026-11-29, phase 3) | Luật `confidence` < 0,6 → `manual` chỉ áp cho output của model. `PUT /rows` không bị luật confidence và được nâng `manual` lên `check`/`agent`, nhưng vẫn qua mọi hậu kiểm khác (từ khoá đổi dữ liệu, whitelist `params`, `literal_id`, target; vi phạm → 422). Cổng thật là người duyệt khác người sửa (phase 6) |
| Bỏ triage/báo cáo cho run checklist (2026-11-29, phase 5) | Điều kiện bỏ qua `RequestFailureTriage` / `RequestRunReport` cho run có `purpose` `checklist_resolve` / `checklist_score` ở `runs.py` được kéo lên phase 5 (trước khi run resolve chạy trên stack và mongchiton). Phase 6 không làm lại phần này |
| Dòng chưa resolve khi duyệt (2026-11-29, phase 6) | Body `POST /decision` có `accept_unresolved: [row_no...]`. Dòng `check` có renderer mà `resolve.count` ≠ 1 và không có trong danh sách → 409 `unresolved_rows`; dòng được giữ thì chạy và ra `error`, danh sách ghi vào approval + audit |
| Lưu kế hoạch đã duyệt (2026-11-29, phase 6) | `checklist_approvals` thêm cột JSON `plan_snapshot` (mọi `RowPlan`, `target_url`, `column_map`, `plan_hash`, `prompt_version`, model, SHA git, `accept_unresolved`), ghi lúc duyệt; migration có rollback. Nền cho acceptance 10 |
| Hook renderer cho check động (2026-11-30, phase 10) | `checklist_renderer.py` được thêm hook tuỳ chọn `resolve` / `pre_assert` / `timeout_extra_ms` (mặc định None, ~12 dòng; tám loại cũ không đổi, test so byte kho mẫu giữ xanh) và `checklist_resolve.py:_entry` được pass-through khoá `requests`. Phase 10 được sửa các test phase 5/6 coi carousel là loại chưa có renderer (`test_checklist_renderer.py`, `test_checklist_resolve.py`, `test_checklist_execution.py`, `test_checklist_runs_routes.py`, `test_checklist_phase5_qa.py`), chỉ đổi giả định đó |
| Sửa F1 trong phase 10 (2026-11-30) | Phase 10 được thêm `network_state` vào `PAGE_LEVEL_KINDS` ở `packages/contracts/src/auto_at/contracts/checklist_analysis.py` (file phase 3, một dòng) vì thiếu nó thì `PUT /rows` trả 422 `target_missing` cho mọi dòng `network_state` |
| Lỗi worker F-W1 (2026-11-30) | `playwright-worker` hỏng khi 2 run đồng thời (kill ở 65 s, ghi 'blocked by execution policy', `execute.ts:401`; phiên agent `unavailable`). Chạy `/h-fix` riêng trước phase 11. **Đã sửa 2026-12-01** (`plan/20261130-2347-fix-worker-concurrency/`, leader PASS r2, QA PASS r2): cổng đồng thời trong worker (mặc định 2, chờ 20 s rồi `worker_busy`), `pids_limit` 512 / `mem_limit` 1536m, timeout/spawn là lỗi hạ tầng, `temporal_max_concurrent_runs`, dòng agent hỏng chạy lại được; oracle `/checklist` và `/checklist-broken` 40/40 ô khớp qua `POST /runs` |
| Định dạng | xlsx và csv |
| Kết quả | Dashboard + xuất xlsx đã điền |
| Locator | Model đề xuất mô tả (role / tên / chữ); run resolve chỉ đọc cho người duyệt thấy phần tử đã khớp; không thấy hoặc khớp nhiều là `error`. Nới ADR-047 Q2 có chủ đích, ghi ở ADR-049 |
| Người duyệt | Bắt buộc khác người tạo ra kế hoạch, có `DECIDE_PROPOSAL` (ADR-047 Q7) |
| Phase 10 | Giữ (check động: carousel, giả lập mạng) |
| Consent phân tích | Dùng lại đồng ý chuyển DOM của Vision cho `claude_cli` (`VisionPolicy.codex.dom_transfer_accepted` và `dom_transfer_provider == "claude_cli"`, `agents/shared/runtime.py:37-78`) cộng `accept_text_transfer: true` ở từng request, có audit. Không đổi contract. Việc nới nghĩa consent DOM sang chữ checklist được ghi trong ADR-049 |
| Triage / báo cáo model | Run của checklist bỏ qua `RequestFailureTriage` và `RequestRunReport` |
| Đồng thời trên production | Tối đa 2 run cùng lúc; tạo mọi lô ngay sau duyệt |
| Dữ liệu thật trước phase cuối | Cho phép: phase 3 gửi tối đa 35 dòng sheet Home cho Claude; phase 5 chạy tối đa 4 run chỉ đọc trên mongchiton.vn |

## Đồng ý chạy production

| Phạm vi | Trạng thái |
| --- | --- |
| Phase 3 bước đo: tối đa 35 dòng sheet Home gửi tới `claude_cli / claude-opus-5-5` | Đã đồng ý 2026-11-29 |
| Phase 5 bước đo: tối đa 4 run chỉ đọc trên `https://mongchiton.vn/` | Đã đồng ý 2026-11-29 — đã dùng hết 4 run (cả 4 bị kill ở 65 s) |
| Phase 5 kiểm lại: tối đa 2 run chỉ đọc, mỗi run ≤ 5 test, trên `https://mongchiton.vn/` (sau khi đổi cách chờ `load` và cỡ lô) | Đã đồng ý 2026-11-29 |
| Phase 12: chạy đầy đủ sheet Home trên mongchiton.vn (số run và số phiên agent ghi khi hỏi) | **Chưa đồng ý** — phase 12 phải hỏi user và ghi kết quả vào bảng này trước khi chạy |

## Mặc định của plan (đổi thì sửa ở phase nêu trong ngoặc)

- Chuỗi ghi vào cột kết quả khi xuất: `Đạt` · `Không có/Sai` · `Cần kiểm tay` (manual và dòng agent) · `Lỗi chạy` ·
  `Chưa chạy` · `Không áp dụng` (phase 7). Sheet Home không có data validation nên chuỗi mới không gây cảnh báo. Mọi
  dòng kiểm chưa có kết quả được ghi `Chưa chạy`; giá trị gốc ở hai cột kết quả bị thay.
- Check hover trên cột mobile: `na` (phase 5).
- Link ngoài: chỉ kiểm `href` và `target="_blank"`, không bấm (phase 5).
- Cỡ lô: phase 5 đo rồi chốt; trường hợp xấu nhất của một lô dưới 60 giây (trần worker 65 giây,
  `workers/playwright/src/execute.ts:288`). Điểm xuất phát: 6 test mỗi run, mỗi test tối đa 8 giây.
- Bằng chứng: ảnh chụp tự động của Playwright cho từng test (`screenshot_on_success` bật); `artifact_policy` tắt trace
  và video khi đạt (phase 6).
- Hạn file: 5 MB; tối đa 500 entry, 50 MB sau giải nén; tối đa 500 dòng kiểm (phase 1).
- File gốc: giữ tới khi xoá tay bằng `DELETE /uploads/{id}`; không có cột hay job hạn giữ (phase 1).
- Lưu chỉnh sửa: theo lô (phase 3, phase 8).
- Mã lỗi: thiếu quyền → 404; xung đột trạng thái → 409 kèm `code` (`reviewer_is_author`, `plan_changed`,
  `resolve_stale`, `checklist_running`, `no_results`, `source_deleted`); file bị từ chối → 422 kèm `reject_reason`; quá
  kích thước → 413. Mã thêm khi cook (2026-11-29): 409 `unresolved_rows`, `not_analyzed`, `invalid_transition`,
  `no_failed_batches`, `source_rejected`, `target_origin_not_allowed`; 422 `transfer_not_acknowledged`,
  `plan_rejected`, `accept_unresolved_invalid`; 409 các mã consent phân tích của phase 3.
- `plan_hash` = sha256 của JSON chuẩn hoá gồm mọi `RowPlan`, `target_url`, `column_map`. Đổi phiên bản renderer không
  buộc duyệt lại; `renderer_version` được ghi vào `checklist_results.detail`.

## API (tiền tố `/api/v1/checklists`; phase 4 viết client cho toàn bộ danh sách này)

| Method, path | Body / tham số | Trả | Phase |
| --- | --- | --- | --- |
| `POST /uploads` | multipart: `project_id`, `file` | `{upload_id, filename, sheets:[{name, hidden, header:[...], row_count}]}` | 1 |
| `DELETE /uploads/{upload_id}` | — | 204 | 1 |
| `POST ` | `{upload_id, sheet_name, column_map, target_url}` | checklist (gọi lại cùng `upload_id` + `sheet_name` trả checklist cũ) | 1 |
| `GET ?project_id=` | — | danh sách | 1 |
| `GET /{id}` | — | checklist + đếm theo lớp và trạng thái | 1 |
| `GET /{id}/rows` | — | dòng kèm `plan`, `resolve` | 1 |
| `POST /{id}/analysis` | `{accept_text_transfer: true}` + `Idempotency-Key` | 202 | 3 |
| `GET /{id}/analysis` | — | trạng thái, tiến độ theo lô, lỗi | 3 |
| `PUT /{id}/rows` | `{rows:[{row_no, plan}]}` | `plan_hash` mới | 3 |
| `POST /{id}/resolve`, `GET /{id}/resolve` | `Idempotency-Key` | 202 / trạng thái | 5 |
| `POST /{id}/decision` | `{approved, reason, plan_hash}` | quyết định | 6 |
| `POST /{id}/runs` | `{only_failed_batches?}` + `Idempotency-Key` | 202 | 6 |
| `GET /{id}/results` | — | ma trận dòng × viewport (kèm `run_id`, `artifact_id` ảnh, `session_id`) + tiến độ | 6 |
| `GET /{id}/export.xlsx` | — | file | 7 |

Mọi route ghi dùng `require_csrf`. Quyền: tải lên, phân tích, sửa, resolve = `SUBMIT_GENERATION`; duyệt =
`DECIDE_PROPOSAL`; chạy = `CREATE_RUN`, cộng `SUBMIT_GENERATION` khi kế hoạch có dòng `agent`; xem và xuất = `READ`.

## Máy trạng thái checklist

`parsed` → `analyzing` → `analyzed` → `resolved` → `approved` → `running` → `done`.
Cạnh lùi: `analyzing` → `parsed` khi phân tích hỏng (ghi `failure_reason`); `resolved` / `approved` / `done` → `analyzed`
khi sửa dòng (kết quả cũ giữ gắn với approval cũ); sửa dòng khi `running` bị 409 `checklist_running`; `done` →
`running` khi chạy lại.

## Phase

| # | Tên | File phase | Trạng thái | Phụ thuộc | Owner | QA |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Tải lên, đọc file, sáu bảng | `phase-01-upload-parse.md` | completed | — | be-developer | required |
| 2 | Worker trả kết quả từng test | `phase-02-worker-per-test-results.md` | completed | — | fe-developer | required |
| 3 | Phân tích bằng Claude, sửa bảng | `phase-03-llm-analysis.md` | completed | 1 | be-developer | required |
| 4 | Dashboard: danh sách, tải lên, map cột | `phase-04-dashboard-upload.md` | completed | 1 | fe-developer | required |
| 5 | Renderer, resolve, fixture, ADR-049 | `phase-05-renderer-resolve.md` | completed | 2, 3 | both | required |
| 6 | Duyệt, chạy lô, gom kết quả | `phase-06-approve-run-results.md` | completed | 5 | be-developer | required |
| 7 | Xuất xlsx đã điền | `phase-07-export-xlsx.md` | completed | 6 | be-developer | required |
| 8 | Dashboard: xem bảng, duyệt, kết quả | `phase-08-dashboard-review-results.md` | completed | 3, 5, 6, 7 | fe-developer | required |
| 9 | Dòng agent | `phase-09-agent-rows.md` | completed | 6 | be-developer | required |
| 10 | Check động: carousel, giả lập mạng | `phase-10-dynamic-checks.md` | completed | 5, 6 | be-developer | required |
| 11 | Kiểm offline toàn bộ, graph, tài liệu | `phase-11-offline-qa-graphs-docs.md` | completed | 1–10 | both | required |
| 12 | Chạy thật trên mongchiton.vn | `phase-12-live-mongchiton.md` | pending | 11 + đồng ý user | both | required |

Phase 1 và 2 chạy song song được; phase 4 song song với 3; phase 7, 9, 10 độc lập với nhau. QA của phase 9 và 10 có
thể làm trong một lượt.

**Ngoại lệ luật "một file một phase" (có chủ đích; mỗi phase chỉ THÊM, không sửa phần của phase khác):**
- `apps/control-plane/api/v1/router.py`: phase 1, 3, 5, 6, 7 mỗi phase thêm một dòng đăng ký.
- `apps/control-plane/api/v1/dependencies/checklists.py` (phase 1 tạo): phase 3, 5, 6, 7 thêm provider use case của mình.
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` (phase 1 tạo): phase 3, 5, 6, 7, 9 thêm
  phương thức của mình.
- `apps/control-plane/application/runs.py`: phase 3 thêm nhánh event phân tích trong `PublishOutbox`; phase 5 thêm điều
  kiện bỏ qua triage và báo cáo cho run của checklist (kéo lên từ phase 6, user duyệt 2026-11-29).
- `apps/control-plane/infrastructure/workflows/temporal.py` và `apps/control-plane/api/v1/routes/runs.py`: phase 5 thêm
  một đối số `SqlAlchemyCatalogRepository(session)` khi dựng `RequestFailureTriage` / `RequestRunReport` (cần để chặn
  triage/báo cáo cho run checklist; ghi nhận 2026-11-29).
- `apps/control-plane/infrastructure/workflows/temporal_worker.py`: phase 3 dựng processor phân tích.
- `apps/control-plane/application/checklist_renderer.py` (phase 5 tạo): phase 10 thêm một dòng đăng ký hai loại check.
- `apps/control-plane/api/v1/routes/checklist_runs.py` (phase 6 tạo): phase 9 thêm đăng ký bước gửi và bước chiếu kết quả.
- `apps/dashboard/app/checklist-api.ts`, `checklist-types.ts`, `workers/playwright/src/fixtures/checklist-api-mock.ts`
  (phase 4 tạo): phase 8 được thêm hàm, kiểu và dữ liệu giả.
- `packages/contracts/fixtures/checklist-specs/` (phase 5 tạo): phase 10 thêm mẫu của hai loại check động.
- `benchmarks/targets/task-ui/`: phase 5 tạo hai trang fixture và oracle; phase 10 chỉ thêm vùng mới và dòng oracle mới.

## Rủi ro chung

- (QA phase 6, 2026-11-29) Hạn 600 s của run chấm điểm tính từ lúc tạo run, mà mọi lô được tạo ngay sau duyệt và chỉ 2 run chạy
  đồng thời: sheet 196 dòng (~100 run) có thể làm các lô cuối bị chốt `error run_timeout` dù chưa tới lượt. Phải đo và
  nâng hạn hoặc chia đợt trước phase 12 (phase 11 kiểm trên fixture lớn).

- Khớp nhầm phần tử: mô tả "logo" có thể khớp ảnh khác. Giảm bằng resolve + mắt người duyệt, không loại bỏ hết; phase
  12 đo tỉ lệ này bằng kiểm tay.
- Bộ kiểm source Python chặn theo từ cả trong chuỗi (`packages/contracts/src/auto_at/contracts/execution.py:13-18`):
  `net`, `fetch`, `process`, `Worker`… Cách thoát ký tự chưa chạy thử; phase 5 có test riêng.
- Reporter JSON chưa thử trong image worker; phase 2 mở đầu bằng spike.
- Handler phân tích chạy trong vòng `PublishOutbox` và giữ vòng tới 120 giây mỗi lô (giống event sinh test hiện có);
  trong lúc đó run khác chờ publish.
- `GET /results` có ghi (chiếu kết quả khi đọc) dưới quyền `READ`; phải idempotent và an toàn khi đọc song song.
- Chưa có số đo thời gian một run và một lần gọi model; phase 3 và 5 đo và ghi lại.
- Proxy Next với file lớn chưa kiểm bằng chạy thật (phase 4).
- File checklist thật không được commit: test đọc qua `CHECKLIST_SAMPLE_XLSX` trỏ ra ngoài repo; báo cáo chỉ ghi số
  đếm, không dán nguyên văn dòng.
