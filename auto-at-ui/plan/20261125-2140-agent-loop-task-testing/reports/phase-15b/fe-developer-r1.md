STATUS: DONE
CONTEXT_CHECK: ok

# Phase 15b - fe-developer r1

## CONTEXT_CHECK
- conventions: `docs/code-standards.md` (trỏ tới `AGENTS.md`, đã đọc); không có `design-guidelines.md`/`api-conventions.md`, bám component sẵn có.
- graphs: `vision-dashboard` (cập nhật).
- blast radius (hgraph brief): 12 file bị phụ thuộc / 28 file phụ thuộc (generation-api.ts, vision-dashboard.tsx).

## Impact inventory (ngắn)
- Màn: tab Vision Agent, panel "Test draft" (form giá trị). Không màn khác.
- Contract BE: `GET /api/v1/vision/explorations/{id}/test-draft/inputs` -> `{owned_test_target, type_steps:[{step_index, locator_name, text_chars}]}`; lỗi 404 / 409 `detail.code` đi qua `ControlPlaneError` + `draftFailureMessage` sẵn có.
- State: không store mới; `steps`/`values` trong component như phase 15.
- Trạng thái: loading (nút khoá), `owned_test_target:false`, answer sai hình dạng, lỗi 404/409/500, `type_steps` rỗng (hint "types no values"), nhập đủ/gửi.
- A11y: nhãn `Step n: Type into field “name”`, gợi ý `aria-describedby` đổi thành "Needs exactly N characters · M typed".

## Thay đổi
- `apps/dashboard/app/generation-types.ts`: kiểu `AgentTaskDraftInputs`.
- `apps/dashboard/app/generation-api.ts`: `getAgentTaskDraftInputs` (GET, no-store, không body, hỗ trợ signal).
- `apps/dashboard/app/components/agent-task-draft-model.ts`: bỏ `typeSteps` (suy từ `/trace`) và import `operationLabel`/`VisualOperation`/`VisualLocator`; thêm `draftInputs(value)` -> `{owned, steps:[{position,label,textChars}]} | null` (kiểm hình dạng, `text_chars` phải là số nguyên >= 1, sai thì null, không đoán). Khoá/số bước = vị trí trong mảng (không dùng `step_index`, vì lặp).
- `agent-task-draft-panel.tsx`: `openForm` gọi route mới (một nguồn); `owned:false` -> không mở form, thông báo `notOwned`; null -> thông báo "could not be read"; lỗi route -> `failureText` như cũ. Mỗi ô hiện "Needs exactly N characters · M typed" (không placeholder, không điền sẵn). Không còn dùng `getVisualTrace` ở panel.
- Dashboard không chặn gửi theo độ dài (nút vẫn chỉ cần ô không rỗng); BE vẫn là bên quyết (`input_value_mismatch`). Không đụng phần xoá-sau-gửi/autocomplete/URL/storage.
- Test: `agent-task-draft-model.test.ts` (thay ca `typeSteps` bằng `draftInputs`: thứ tự/nhãn/độ dài, `step_index` lặp, rỗng, owned false, 14 dạng sai hình dạng -> null); `generation-api.test.ts` (+2 ca: GET đúng URL/no-store/không Idempotency-Key/không body; 404/409 giữ code, rớt `operation_id`); spec: mock `agentDraftApi` thay route `/trace` bằng route `/test-draft/inputs` (có tuỳ chọn `inputs`, `step_index` lặp), ca eligible kiểm "Needs exactly 18 characters · 18 typed" và "Needs exactly 5 characters · 0 typed" và đúng 1 GET; +6 ca "không dùng được" (owned false, thiếu `text_chars`, 409 evidence_expired, 409 session_not_completed, 404, 500): form không mở, không textbox, không POST.
- Graph `docs/graphs/vision-dashboard.md`: sửa mục phase 15 (route mới, nguồn duy nhất, hàm mới); `hgraph sync vision-dashboard --apply`. Không file mới.

## Output thật
```
apps/dashboard: npm run typecheck -> tsc --noEmit, không lỗi
apps/dashboard: npm run lint      -> eslint ., không lỗi
apps/dashboard: npm test          -> ℹ tests 80  ℹ pass 80  ℹ fail 0
workers/playwright: npm run typecheck -> tsc --noEmit, không lỗi
spec vision-dashboard.spec.ts (wrapper foreground, dev server 3107):
  Running 88 tests using 1 worker ... 88 passed (3.8m)   (log: reports/phase-15b/playwright-full.out)
hgraph check -> hgraph check — 8 graph, 556 file source / ✔ Không có vấn đề.
hgraph check --changed -> exit 1: chỉ uncovered-changed của các file BE/tracked chưa commit (false positive tiền tố auto-at-ui/ đã biết); hgraph which: generation-api.ts, agent-task-draft-panel.tsx -> vision-dashboard.
```
Chưa chạy `uv run pytest tests/test_dashboard_route_contracts.py` (không đụng BE/route; phần BE do be-developer). Chưa xem lại bằng mắt ảnh form mới (spec chụp `agent-draft-form.png` trong test-results, chỉ kiểm bằng khẳng định text).

## Lưu ý / quyết định để leader soát
1. Rủi ro hồi quy nhỏ: BE trả `owned_test_target:false, type_steps:[]` cả khi cờ tắt và phiên không có bước `type` (không phân biệt được). Theo tiêu chí 8 ("owned false thì form không mở") dashboard chặn mở form -> phiên không gõ gì ở project chưa bật cờ không tạo được draft từ dashboard (phase 15 trước đây cho phép, gửi `values: []`). Muốn giữ hành vi cũ: cho mở form rỗng khi `owned:false`, để POST tự trả `input_value_not_allowed` nếu có bước `type`. Cần PM/leader quyết; mặc định tôi theo chữ của phase.
2. Sự cố trong lúc làm: một lệnh thay chuỗi trong `vision-dashboard.spec.ts` khớp nhầm vị trí đầu file và xoá 7 dòng của `fixture()`; đã khôi phục nguyên văn từ `git show HEAD` và kiểm `git diff` (chỉ còn 1 dòng bị xoá là dòng import, các phần khác là cộng thêm). Spec 88 passed sau khôi phục.
3. `hgraph sync --apply` ghi lại bảng tự sinh nên diff của `vision-dashboard.md` lớn (xuống dòng/bảng), nội dung đổi thật chỉ ở mục phase 15.

## ASK_PM
- question: Khi project chưa bật `vision_owned_test_target` và phiên không có bước `type`, có cho mở form (gửi `values: []`) không?
  context: GET trả `false, []` cho cả hai tình huống nên FE không phân biệt được; hiện FE chặn theo tiêu chí 8.
  blocked_on: không chặn xong phase; chỉ ảnh hưởng ca biên.

## GRAPH_UPDATE
- graph đã cập nhật: vision-dashboard
- file mới đã đưa vào graph: không có (không tạo file mới)
- hgraph check: `8 graph, 556 file source — ✔ Không có vấn đề.`

## Dọn dẹp
Dev server wrapper đã dừng (port 3107 chỉ còn TIME_WAIT). Không commit, không sửa Python/BE.
