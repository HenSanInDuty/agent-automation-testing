STATUS: DONE (code, unit test, spec UI xanh; mục "một lượt đi trên stack thật" để QA vì dashboard container còn là bản cũ)

# Phase 8 — fe-developer r1: dashboard xem bảng, duyệt, kết quả

CONTEXT_CHECK
- conventions: `AGENTS.md` (đọc nguyên văn), `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md), `docs/architecture.md` mục "Governed generation experience"; không có `docs/api-conventions.md` / `docs/design-guidelines.md` (repo không có) nên bám 3 file cùng loại (`runs/[id]/page.tsx`, `checklists/page.tsx`, `components/confirm-dialog.tsx`, `data-table.tsx`, `status-badge.tsx`, `runs/_components/artifacts-section.tsx`)
- graphs: `vision-dashboard` (hgraph brief: file phase 4 chưa thuộc graph nào; graph `checklist-dashboard` lập ở phase 11); `agent-task-draft` không đụng
- blast radius: 6 file phụ thuộc vào 3 file phase 4 tôi sửa/mở rộng (`checklist-model.test.ts`, `map-columns.tsx`, `upload-dialog.tsx`, `checklists/page.tsx`, 2 spec phase 4); 1 file nền (`api-client.ts`). Spec phase 4 chạy lại cùng lượt này: xanh.

CONVENTION_ISSUE: không có.

## Impact inventory (đã nộp trước khi sửa, rút gọn)
- Route: `/checklists/[id]` (mới). Danh sách `/checklists` không đổi.
- State & data: không store chung; state cục bộ của trang. Poll 2000 ms chỉ endpoint tổng hợp: `GET /analysis` (state `analyzing`), `GET /resolve` (chỉ giữa lúc bấm "See matched elements" và `resolved`), `GET /results` (state `running`). Dừng ở `analyzed` / `resolved` / `approved` / `done` và khi rời trang (`clearInterval` trong cleanup).
- Contract với backend: đối chiếu với `routes/checklist_*.py` thật, xem mục "Lệch API" bên dưới.
- Token/style: component sẵn có (`DataTable`, `NativeSelect`, `Sheet`, `ConfirmDialog`, `StatusBadge` với `tone`, `Section`, `Alert`, `Progress`); không màu riêng.
- Trạng thái: loading, 404 (không quyền), 5xx, 409 theo từng `code`, 422, rỗng ("No rows match"), dữ liệu dài (cắt 200 ký tự, `break-words`), đang chạy.
- Responsive: 1280×720 và 390×844; bảng cuộn ngang trong thẻ (như phase 4), không tràn trang.
- A11y: `aria-label` kèm số dòng cho mọi select / nút trong bảng (kiểm bằng code trong spec), ô trong sheet có label hiển thị + `aria-label` chứa số dòng, `role=alert` cho lỗi, `aria-live` cho "n unsaved changes", chữ + số cho bảy trạng thái (không chỉ màu).

## File tạo
- `apps/dashboard/app/checklists/[id]/page.tsx` (295 dòng)
- `apps/dashboard/app/checklists/_components/review-table.tsx` (bảng + bộ lọc `RowFilters`), `row-sheet.tsx`, `result-matrix.tsx` (ma trận + `ResultSummary`)
- `apps/dashboard/app/checklist-review-model.ts`, `checklist-review-model.test.ts`
- `workers/playwright/src/checklist-dashboard.spec.ts`

## File sửa (chỉ thêm / chỉnh kiểu theo ngoại lệ plan.md)
- `apps/dashboard/app/checklist-types.ts`: kiểu phase 5–7 phỏng đoán của phase 4 sửa theo API thật (xem dưới); thêm `ResolveEntry`, `RowResolve`, `ChecklistDecisionRequest`.
- `apps/dashboard/app/checklist-api.ts`: `decideChecklist` nhận `ChecklistDecisionRequest` (có `accept_unresolved`). Các hàm còn lại đã đủ (phase 4 viết đủ cả bảng API).
- `workers/playwright/src/fixtures/checklist-api-mock.ts`: thêm API giả cho `GET/POST /analysis`, `PUT /rows`, `GET/POST /resolve`, `POST /decision`, `POST /runs`, `GET /results`, `GET /runs/{id}/artifacts/{id}` (PNG), kèm dựng 196 dòng, `seedChecklist(state, state)`; phần phase 4 không đổi (spec phase 4 vẫn 24/24).
- `docs/graphs/vision-dashboard.md`: `hgraph add` 7 file mới (đã chuẩn hoá về LF; hgraph tự sinh lại khối Mermaid nên diff lớn hơn 14 dòng thêm).
- Không đụng file backend, không đụng file phase khác. Không thêm dependency.

## Hành vi đã làm (theo "Các bước thực hiện" 1–6)
1. `checklist-review-model.ts`: lọc (lớp, khu vực, "needs a look" = thiếu plan / confidence < 0.6 / bị hạ xuống manual bởi nền tảng / `count` ≠ 1), diff theo lớp liên quan (`relevant`, undo đổi lớp thì hết "unsaved"), `shouldPollChecklist`, nhãn bảy trạng thái kết quả, `approvalSummary/approvalText`, `actionsFor` (điều kiện bật từng nút), `reviewErrorView` (mỗi mã 409 một thông báo riêng, 18 mã; 422 `transfer_not_acknowledged`, `plan_rejected`, `accept_unresolved_invalid`), `clip(…, 200)`, `summarizeResults` (số "đạt" chỉ là `pass`, không gồm `agent_advisory`).
2. Bảng: `DataTable` + `NativeSelect` lớp + nút `Open` mở `Sheet`. Trình sửa trong sheet dựng từ khoá thật của `plan.params` / `plan.target` (không viết riêng theo loại check); kiểu giá trị giữ nguyên (số vẫn là số, cờ vẫn là cờ). Body `PUT /rows` chỉ gồm dòng đổi, chỉ gồm trường có nghĩa với lớp.
3. Ma trận: link `Open run` → `/runs/{run_id}`; ảnh `<img src=artifactDownloadUrl(...)>` (đã kiểm route artifact: `Response(content, media_type=content_type or octet-stream)`, KHÔNG có `Content-Disposition`, tức inline → dùng thẻ img; lỗi tải ảnh thì hiện link tải). Dòng `agent_advisory`: nhãn "Agent suggestion" + "Not counted as passed." + link `/agent?vision={session_id}`; không cộng vào số đạt.
4. `html_excerpt`, `detail.message`, nội dung dòng: hiển thị như chữ, cắt 200 ký tự, không `dangerouslySetInnerHTML`; spec chứng minh `<script>` không chạy (`window.__pwned` undefined, 0 phần tử `script` trong sheet/ma trận).
5. Spec UI với API giả dùng chung, đi hết luồng ở 1280×720 và 390×844.
6. Test, typecheck, lint, spec (kết quả bên dưới).

Luồng theo `state`: `parsed` → "Analyse rows" → hộp xác nhận (provider, model, số dòng, nêu rõ cái gì không gửi) → `POST /analysis {accept_text_transfer:true}` + `Idempotency-Key` → tiến độ theo lô. `analyzed` → sửa/lưu → "See matched elements" → `POST /resolve` → poll → `resolved`. `resolved` → "Approve plan" → `ConfirmDialog` tóm tắt (dòng mỗi lớp, số run, số dòng không khớp / kiểm tay) → `POST /decision` kèm `plan_hash`; 409 `unresolved_rows` liệt kê số dòng và có nút "Approve and keep these rows" gửi lại với `accept_unresolved`. `approved` → "Run on desktop and mobile" → `POST /runs` kèm `Idempotency-Key`. `running` / `done` → ma trận, "Run failed batches again" (`only_failed_batches`), "Download filled xlsx" (`<a href>` tới `/export.xlsx`) kèm chữ "Both result columns in the file will be written again with these results."

## Lệch API (so với client/kiểu phase 4) và chỗ cần lưu ý cho leader
- `ChecklistResults` thật: `{checklist_state, approval_id, plan_hash, plan_current, runs_total, runs_done, counts, rows:[{row_no,row_class,check_kind,cells:{desktop,mobile}}]}`, ô có thêm `detail` (không có `state`/`progress`/`desktop`/`mobile` ở cấp dòng như phase 4 đoán). Đã sửa kiểu.
- `ResolveStatus` thật: `{state(none|running|completed), checklist_state, failure_reason, resolved_plan_hash, run_ids, batches_total, batches_done}`. `ChecklistDecision` thật có `id, checklist_id, created_at, replayed` (không có `decided_at`). `ChecklistRunsAccepted` thật: `{checklist_state, approval_id, run_ids, batches_created, replayed}`. Body `POST /decision` có `accept_unresolved`. Đã sửa kiểu và `decideChecklist`.
- `GET /analysis` trả `provider/model = null` cho tới khi có yêu cầu phân tích đầu tiên, nên hộp xác nhận không đọc được provider/model từ API trước lần đầu: dashboard giữ hằng `analysisTarget = claude_cli / claude-opus-5-5` (phản chiếu `ANALYSIS_PROVIDER/ANALYSIS_MODEL` của contract) và ưu tiên giá trị server khi có. Đề nghị backend trả hai trường này ngay ở `state: none` để bỏ hằng.
- `GET /results` không mang `item/content` của dòng: dashboard ghép với `GET /rows` theo `row_no`.
- Số run của hộp duyệt: không có endpoint nào cho số run chấm điểm trước khi duyệt; dùng `batches_total` của `GET /resolve` vì `render_checklist` chia lô giống nhau cho `resolve` và `score` (cùng `_chunks`). Nếu phase 9/10 đổi cách chia lô chấm điểm khác resolve thì số này lệch; dòng agent không tính vào đây.
- `GET /{id}` vẫn báo `running` cho tới khi có người gọi `GET /results` (việc chuyển `running → done` xảy ra khi đọc results). Dashboard xử lý bằng cách poll `/results` rồi nạp lại `GET /{id}`.
- Chữ giao diện: dashboard hiện có toàn tiếng Anh nên dùng tiếng Anh. Tương ứng với nhãn tiếng Việt trong phase file: "cần sửa mô tả" = "Needs description fix"; "sẽ kiểm tay" = "Will be checked by hand"; "Gợi ý của agent" = "Agent suggestion"; "hai cột kết quả trong file sẽ được ghi lại" = "Both result columns in the file will be written again with these results." Spec khẳng định theo bản tiếng Anh. Cần đổi sang tiếng Việt thì báo.
- Dòng agent ở backend hiện (phase 9 chưa làm) ra `not_run` kèm `detail.code = agent_rows_not_enabled` cho desktop; dashboard hiện "Not run yet" + "Agent rows do not run yet.".

## Ladder cho file / helper ngoài plan
- Không tạo file ngoài danh sách "File liên quan". `RowFilters` (trong `review-table.tsx`) và `ResultSummary` (trong `result-matrix.tsx`) là component phụ nằm trong file plan đã ghi; mọi hàm thuần nằm trong `checklist-review-model.ts`. Các export không có trong plan (`relevant`, `withClass/withTarget/withParam`, `planGap`, `joinResults`, `filterResults`, `cellNote`, `clip`…) đều là hàm thuần có unit test, cần cho trình sửa tham số chung / ma trận / chống XSS; không có dependency mới.
- Mock: thêm `seedChecklist`, `buildRows`, `modelPlan`, `resultRows` và các hằng (`runId`, `sessionId`, `artifactId`, `pageMessage`, `problemRowNos`, `rowCount`) vì spec cần dựng trạng thái từng bước; nằm đúng trong file mock được phép thêm.
- Cấu hình Playwright tạm (khởi `next dev` qua `webServer`) nằm ở scratchpad ngoài repo: `C:/Users/hen/AppData/Local/Temp/claude/920469b1ee901aec/7d25bfb7-77f6-4a43-b062-e19821b0b8c8/scratchpad/pw-checklist.config.cjs`; không đưa vào repo.

## Kết quả kiểm tra (output thật)

Unit test dashboard (`apps/dashboard`, `node --experimental-strip-types --test`; script `pnpm test` không có pnpm trên PATH nên chạy đúng lệnh của script):
```
ℹ tests 112
ℹ suites 0
ℹ pass 112
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
```
Trong đó `checklist-review-model.test.ts` có 20 test (lọc, diff + undo, poll dừng ở analyzed/resolved/approved/done, điều kiện nút, tóm tắt duyệt, bảy nhãn có chữ, số "đạt" không gồm agent_advisory, 18 mã 409 mỗi mã một câu, 404/413/5xx/422, cắt 200 ký tự theo ký tự, link run/ảnh/agent).

Typecheck và lint:
```
dashboard tsc --noEmit            -> exit 0
dashboard eslint .                -> exit 0
worker    tsc --noEmit            -> exit 0
worker    eslint src/checklist-dashboard.spec.ts src/fixtures/checklist-api-mock.ts -> exit 0
```
Ghi chú: `eslint src` toàn worker báo 23 lỗi sẵn có ở file tôi không đụng (`exploration-strategy-benchmark.ts`, `vision-contract.ts`, `vision-dom.spec.ts`, `origin-guard.cjs`, `qa-page-text.spec.ts`, …: `no-explicit-any`, `no-require-imports`, `prefer-const`), không do phase này.

Spec UI (dashboard dev `next dev` cục bộ cổng 3108 do Playwright `webServer` dựng; control plane giả `fixtures/checklist-api-mock.ts`; không docker, không rebuild container):
```
VISION_DASHBOARD_URL=http://127.0.0.1:3108 node node_modules/@playwright/test/cli.js test --config <scratchpad>/pw-checklist.config.cjs
  (SPEC_MATCH="checklist-{dashboard,upload}.spec.ts")
  55 passed (2.6m)
```
= 31 test của phase 8 (15 ca × 2 viewport + 1 ca rời trang) + 24 test của phase 4 (spec upload). **Số chạy 55, bỏ qua 0, thất bại 0.** Lần chạy đầu của spec phase 8: 22 xanh / 9 đỏ, đã sửa:
- selector `Open row 7` khớp cả "Open row 70…" (lỗi của spec) → `exact: true`;
- đổi lớp rồi đổi lại vẫn còn "1 unsaved change" vì `withClass` để lại `manual_reason` (lỗi thật của model) → thêm `relevant()` để so và gửi chỉ trường có nghĩa với lớp, kèm unit test;
- 390×844: nút "Approve and keep these rows (they will report an error)" làm tràn ngang (417 > 390) → rút nhãn, cho xuống dòng, chuyển giải thích vào thông báo;
- nhìn render thấy chữ ghi chú ô ma trận tràn ra cột bên cạnh (`TableCell` mang `whitespace-nowrap`) → `whitespace-normal`; ô chọn lớp ở 390 px bị co hết chữ → `min-w-24`; đưa cột Class lên trước Content.
Sau các sửa này chạy lại toàn bộ: 55/55 xanh.

Các ca spec phủ theo "Spec UI": bảng 196 dòng giả; đổi lớp một dòng rồi lưu (body chỉ dòng đổi); đổi lớp phản hồi < 200 ms (đo trong trang, từ lúc phát `change` tới khi chữ "1 unsaved change" hiện); poll (resolve) không ghi đè thay đổi chưa lưu; duyệt gửi đúng `plan_hash` (`{approved:true, reason:null, plan_hash}`); 409 `plan_changed` / `reviewer_is_author` / `unresolved_rows` (liệt kê "Rows: 3, 9" và gửi lại với `accept_unresolved:[3,9]`); 404 (không quyền) khi nạp trang và khi duyệt; 5xx; trạng thái đang tải; ma trận đủ bảy trạng thái; `<script>` trong `html_excerpt` và trong `detail.message` hiển thị như chữ; link xlsx đúng đường dẫn; poll dừng ở `analyzed` / `resolved` / `done` và dừng khi rời trang; không poll từng run (không có `GET /runs/{id}`); `scrollWidth <= innerWidth` ở cả hai viewport tại: mọi trạng thái, hộp xác nhận phân tích, tiến độ, bảng 196 dòng, sheet, hộp duyệt, thông báo lỗi, ma trận.

## Nhìn UI thật
Ảnh ở `plan/20261129-0856-checklist-upload/reports/phase-08/screens/` (`desktop|mobile` × `1-resolved`, `2-row-sheet`, `3-approve-dialog`, `4-unresolved`, `5-results`, `6-matrix`; chụp trước vài chỉnh nhỏ về chữ hộp duyệt). Đã xem: desktop-1, desktop-3, desktop-6 (trước và sau sửa), mobile-1 (trước và sau sửa), mobile-2, mobile-4, mobile-5. Kết luận từ ảnh: bố cục ổn ở hai viewport sau các sửa trên; bảng cuộn ngang trong thẻ ở 390 px (cột Class hiện ngay, Notes/Details sau khi cuộn); ảnh chụp trong ma trận là PNG 1×1 của API giả nên khối màu hồng là bình thường.
Chưa xem bằng mắt: sheet ở 1280 (đã xem ở 390), chế độ tối, thứ tự focus trong sheet (dùng mặc định Radix, spec chỉ kiểm Escape đóng), ma trận với ảnh thật.

## Chưa xác minh / để QA
- **Một lượt đi trên stack thật (không API giả) với fixture `/checklist`: để QA.** Cần phiên chính dựng lại container dashboard (bản hiện tại chưa có `/checklists/[id]`). Gợi ý kịch bản: tạo checklist từ upload → "Analyse rows" (cần Vision policy bật consent `claude_cli` + bridge sống; thiếu thì kiểm thông báo mã tương ứng và liên kết "Open Vision settings" trỏ `/`) → sửa 1 dòng, lưu → "See matched elements" → duyệt bằng tài khoản KHÁC người tải/tạo/sửa (nếu cùng người phải ra 409 `reviewer_is_author`) → chạy → xem ma trận, mở ảnh, tải `/export.xlsx` (kiểm file mở được và hai cột kết quả đúng). Đồng thời kiểm trên stack thật: `<img>` tới `/api/v1/runs/{run}/artifacts/{id}` hiện ảnh (cookie phiên; nếu `NEXT_PUBLIC_CONTROL_PLANE_URL` khác origin thì `<img>` có gửi cookie không), số run trong hộp duyệt khớp số run thực tạo.
- Phiên đăng nhập bằng cookie thật chưa thử (spec dùng `/auth/me` giả).
- Trạng thái rỗng "No rows match" của bảng đã dựng nhưng không có assertion riêng.
- Rủi ro đã ghi ở plan "hạn 600 s của run chấm điểm" không liên quan phần dashboard; không đụng.

## Dọn dẹp
- `next dev` cổng 3108 do Playwright mở và tự dừng khi spec xong; `netstat` chỉ còn socket `TIME_WAIT`, không còn LISTEN. Không mở container / tiến trình nền nào. Spec chụp ảnh tạm `p8-shots.tmp.spec.ts` đã xoá khỏi `src/`. `apps/dashboard/.next` là thư mục gitignored đã có từ 2026-11-27 (dev run cũ), `next dev` ghi lại vào đó.
- Một lệnh bash trong lúc làm bị treo chờ stdin (python heredoc lồng); đã kill tiến trình mồ côi (PID 40745), `ps` xác nhận hết.

GRAPH_UPDATE
- graph đã cập nhật: `vision-dashboard` (thêm 7 file; `hgraph check vision-dashboard` -> "✔ Không có vấn đề."). Nên lập graph `checklist-dashboard` ở phase 11 gồm toàn bộ file checklist của dashboard (phase 4 + phase 8) rồi gỡ 7 file này khỏi `vision-dashboard` nếu muốn tách.
- file mới đã đưa vào graph: `apps/dashboard/app/checklist-review-model.ts`, `apps/dashboard/app/checklist-review-model.test.ts`, `apps/dashboard/app/checklists/[id]/page.tsx`, `apps/dashboard/app/checklists/_components/review-table.tsx`, `row-sheet.tsx`, `result-matrix.tsx`, `workers/playwright/src/checklist-dashboard.spec.ts`
- hgraph check --changed: exit 1, chỉ một loại báo `[uncovered-changed]` cho 128 file đang đổi, KHÔNG có drift/stale; không có file nào của 7 file mới ở trên trong danh sách. Trong danh sách là file của phase khác (toàn bộ backend checklist, `app-shell*`, `api-client.ts`, `execute.ts`, `contract.spec.ts`, …) và file phase 4 tôi chỉ chỉnh kiểu/thêm hàm (`checklist-api.ts`, `checklist-types.ts`, `fixtures/checklist-api-mock.ts`, cùng `checklist-model*.ts`, `checklists/page.tsx`, `upload-dialog.tsx`, `map-columns.tsx`, 2 spec upload) vì chưa thuộc graph nào cho tới phase 11 (phase 4 đã ghi lý do). Phần lớn trùng với cảnh báo "false positive với file tracked chưa commit" trong memory; phần còn lại là file chưa có graph thật.
