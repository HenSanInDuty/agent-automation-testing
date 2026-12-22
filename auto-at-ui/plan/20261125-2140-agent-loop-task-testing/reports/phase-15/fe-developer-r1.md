STATUS: DONE
CONTEXT_CHECK: ok (1 khoảng trống hợp đồng BE, xem ASK_PM)

# Phase 15 (B1) - fe-developer r1: dashboard yêu cầu và duyệt bản nháp từ phiên agent-loop

## CONTEXT_CHECK
- conventions: `docs/code-standards.md` (chỉ mục trỏ tới `AGENTS.md`), `AGENTS.md` đọc nguyên văn (TypeScript chỉ cho dashboard/worker; dashboard là client mỏng). Repo không có `docs/design-guidelines.md`/`api-conventions.md`; bám component sẵn có (`Section`, `Notice`, `CheckboxField`, `FormField`, `VisionTaskAssessmentPanel`).
- graphs: `vision-dashboard`, `agent-task-draft` (đọc), cập nhật `vision-dashboard`.
- blast radius (hgraph brief): 32 file bị phụ thuộc / 29 file phụ thuộc cho 6 file mục tiêu.

## Impact inventory
- Màn hình: tab Vision Agent (`/agent?vision=`: panel mới trên chi tiết phiên đã `completed` có assessment) và tab Playwright test (`/agent?draft=`: màn duyệt draft có `agent_trace_source`).
- Component: MỚI `agent-task-draft-panel.tsx` (`AgentTaskDraftPanel`, `AgentTaskDraftReview`, `DisposableCredentialsAck`), `agent-task-draft-model.ts` (hàm thuần), `agent-task-draft-model.test.ts`. SỬA `vision-dashboard.tsx` (gắn panel), `generation-dashboard.tsx` (review + hộp xác nhận + chữ lỗi duyệt), `generation-api.ts`, `generation-types.ts`, hai file test, spec Playwright (chỉ thêm ca). `vision-task-assessment*.tsx`/`vision-session-detail.tsx` KHÔNG đụng.
- State & data: state tạm trong component (`values: string[]`); không store/context/query key mới. Contract BE dùng: `GET /vision/explorations/{id}/consistency` (`eligible`, `reasons`, `status_counts`, ...), `GET /vision/explorations/{id}/trace` (suy ra bước `type`), `POST /vision/explorations/{id}/test-draft` (body `{values}`, header `Idempotency-Key`, CSRF; 201 tạo / 200 dùng lại; mã lỗi 404/409/422 dạng `detail.code`), `GET /vision/explorations/{id}/result` (assessment cho màn duyệt), `POST /test-generations/drafts/{id}/decision` (thêm `acknowledge_disposable_credentials` chỉ khi true; lỗi 409 là chuỗi mã thuần `reviewer_must_differ_from_requester` / `disposable_credentials_ack_required` / `owned_test_target_disabled`, thiếu quyền là 404 chung). `provenance`: `agent_trace_source`, `contains_test_values`, `owned_test_target`, `requested_by`, `consistency` (ảnh chụp lúc tạo).
- Design token/style: dùng sẵn `Section`/`Notice`/`Hint`/`StatusBadge`; không màu mới.
- Trạng thái xử lý: đang tải báo cáo, báo cáo lỗi/không đọc được (không nút), không đủ điều kiện (lý do), có/không bước `type`, đang gửi (khoá input), thành công (201 và 200 dùng lại), lỗi API theo mã, màn duyệt: assessment đang tải/thiếu, ghi chú giá trị test, từ chối duyệt (409 mã, 404).
- Responsive: panel và màn duyệt kiểm ở 1280 và 390 (không tràn ngang, ảnh đã xem).
- A11y: `<form aria-label>`, mỗi input có `<label>` ("Step n: ..."), đếm ký tự gắn `aria-describedby`, checkbox có nhãn, thông báo `role=status/alert`.

## Ladder (file/helper mới)
- `agent-task-draft-panel.tsx`: Delete? không, cần UI. Reuse: `Section` (`components/section.tsx:10`), `Notice/Hint/ItemList/FormField/CheckboxField/Code` (`agent-ui.tsx:51,64,88,80,69,55`), `VisionTaskAssessmentPanel` (`vision-task-assessment.tsx:15`, dùng nguyên cho màn duyệt, đã có dòng "Advisory..."), `getVisualTrace` (`generation-api.ts:74`), `getVisionResult` (`:71`), `apiRequest/idempotencyKey` (`api-client.ts:12,14`). Tự viết chỉ phần ghép.
- `agent-task-draft-model.ts`: reuse `operationLabel` (`vision-operation-model.ts:3`) cho nhãn bước, mẫu `Object.hasOwn` của `vision-task-assessment-model.ts:19-30` và `visionFailureMessage` (`vision-provider-model.ts:73`) cho bảng chữ lỗi. Không dùng thư viện mới.
- Không thêm fixture file (phạm vi chỉ cho 3 file mới); dữ liệu giả nằm trong test/spec.
- `ponytail` không dùng comment đặc biệt; giải thích suy ra bước `type` ở docstring `typeSteps`.

## Tiêu chí xong
1. Panel + form với dữ liệu giả: spec có ca eligible (có 2 bước `type`), không đủ điều kiện (`assessment_inconsistent`+`source_not_modal`), không có bước `type`, báo cáo lỗi 404/không đọc được, lỗi tạo draft `assessment_inconsistent`, `input_value_mismatch`, `input_value_not_allowed`, `credentials_in_source`, `input_value_missing`, `locator_unavailable`. Qua.
2. Giá trị test: không có trong URL, `localStorage/sessionStorage/cookie`, console, DOM hay `input.value` sau khi gửi (spec `holdsNothing` + `console` + `innerHTML`; unit: `clearInputs`, ca "không đụng storage/console/location", `generation-api.test.ts` quét URL/header/storage/console, lỗi API không phản chiếu giá trị; test tĩnh trên mã nguồn panel cấm `localStorage|console.|history|URLSearchParams...`). Input `autocomplete="off"`, không `name`, form `autoComplete="off"`, `spellCheck=false`, `data-1p-ignore`. Kiểm tay bằng mắt: ảnh form (1280) và màn duyệt đã xem.
3. Hộp xác nhận "tài khoản dùng một lần" bắt buộc khi `contains_test_values`; nút "Approve and dispatch once" vô hiệu tới khi tick; gửi `acknowledge_disposable_credentials:true` chỉ khi tick; draft không có giá trị: không có hộp và không gửi trường. Không có nút "chạy" mới (spec khẳng định panel không có nút run/execute/approve; unit test quét nhãn nút).
4. Types/API cập nhật + test: qua.
5. Lệnh kiểm tra: xem dưới.
6. hgraph: xem GRAPH_UPDATE.

## Output thật
```
cd apps/dashboard
npm run typecheck   -> tsc --noEmit  (không lỗi, exit 0)
npm run lint        -> eslint .      (không lỗi, exit 0)
npm test            -> ℹ tests 77  ℹ pass 77  ℹ fail 0  (gồm 11 test model mới, 7 test api mới, 4 test dashboard mới)
workers/playwright: npm run typecheck -> tsc --noEmit (không lỗi)
spec (qua wrapper foreground, xem Môi trường): VISION_DASHBOARD_URL=http://127.0.0.1:3107 playwright test src/vision-dashboard.spec.ts --workers=2 --reporter=list
                    -> 79 passed (3.9m)   (59 ca cũ + 20 ca mới, 0 skipped, 0 failed)
uv run pytest tests/test_dashboard_route_contracts.py  -> lỗi thu thập do môi trường (Settings: Codex bridge bật trong .env local);
CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_dashboard_route_contracts.py -q -> 27 passed, 1 warning in 5.96s
hgraph check        -> hgraph check — 8 graph, 555 file source / ✔ Không có vấn đề.
```
Log thô: `reports/phase-15/npm-test.out`, `playwright-full.out`, `playwright-new.out`.

## Môi trường / lệch khuyến nghị
- `npx.cmd playwright test ...` trong bash báo `'C:\Program' is not recognized`; dùng `node node_modules/@playwright/test/cli.js` (cùng bản 1.50.1). Repo không có `playwright.config`, nên cần dashboard dev chạy sẵn: viết wrapper foreground ở scratchpad (`run-dashboard-spec.mjs`, ngoài repo) bật `next dev -p 3107`, chờ `/agent` sẵn sàng, chạy spec, rồi `taskkill` cả cây; xác nhận không còn LISTEN 3107 và không còn node của tôi.
- pytest cần `CODEX_BRIDGE_ENABLED=false` (giống phase 14).
- `hgraph check --changed` vẫn exit 1 với false positive đã biết (file tracked chưa commit tiền tố `auto-at-ui/`, gồm cả file tôi sửa); `hgraph which` xác nhận mọi file mới/sửa thuộc `vision-dashboard`.

## Việc lệch phạm vi / quyết định để leader soát
1. Vị trí panel: phạm vi cấm sửa `vision-session-detail.tsx` (nơi `VisionTaskAssessmentPanel` được dựng), nên `AgentTaskDraftPanel` gắn trong `vision-dashboard.tsx` NGAY TRÊN `VisionSessionDetail` (trên panel assessment), không "ngay cạnh/dưới". Đặt ngay dưới assessment chỉ cần thêm một dòng vào `vision-session-detail.tsx` (ngoài phạm vi).
2. Ngôn ngữ: UI hiện có bằng tiếng Anh nên nút là "Create test draft" (không phải "Tạo bản nháp test").
3. `generation-dashboard.tsx` `decide()`: khi lỗi, đóng hộp xác nhận (trước đây hộp ở lại che thông báo) để người duyệt thấy chữ lỗi. Thay đổi hành vi nhỏ cho mọi draft.
4. Gating hiển thị panel: `state === "completed"` và có assessment hợp lệ; việc cho tạo hay không chỉ theo `eligible` của API (không sao chép luật).
5. Danh sách bước `type` suy ra từ `/trace` (operation `purpose=explore`, `action_kind=type`, theo `sequence`, nhãn locator đã xác minh). Đây là gợi ý hiển thị; API vẫn là bên quyết định qua `input_value_missing/mismatch`.
6. Input giá trị là `type="text"` (không che) để người nhập kiểm số ký tự; ô có bộ đếm ký tự.
7. "Danh sách bước bị loại": BE hiện từ chối cả draft khi một bước không dựng được, không có danh sách bước bị loại. Màn duyệt hiển thị `stop_conditions` (các assertion bị bỏ) kèm ghi chú đó.
8. `api-client.ts` (chỉ đọc) làm rơi `step_index`/`operation_id`/`consistency` trong `detail` lỗi; FE chỉ nêu được mã, không nêu bước nào.

## ASK_PM
- question: BE nên trả độ dài mong đợi của từng bước `type` (`text_chars`) và/hoặc danh sách bước `type` theo đúng thứ tự gói vết?
  context: Mục tiêu phase yêu cầu form hiển thị "tên locator, độ dài mong đợi". `GET /trace` không có `text_chars` (chỉ `AgentTaskTrace` nội bộ giữ), phase 14 không có route đọc gói vết. FE hiện chỉ hiện tên locator + bộ đếm ký tự đã gõ; người nhập chỉ biết sai độ dài sau khi API trả `input_value_mismatch`.
  blocked_on: phần "độ dài mong đợi" của form (không chặn các tiêu chí 1-6). Cần việc BE nhỏ (route/field additive, vd `GET /vision/explorations/{id}/test-draft/inputs` hoặc thêm `text_chars` vào `/trace`), sau đó FE thêm vài dòng ở `typeSteps` và hiển thị.

## GRAPH_UPDATE
- graph đã cập nhật: `vision-dashboard` (thêm file, bảng tự sinh qua `hgraph sync --apply`, thêm bullet mô tả phase 15 ở "Chạm vào đây thì phải kiểm tra thêm").
- file mới đã đưa vào graph: `apps/dashboard/app/components/agent-task-draft-panel.tsx`, `apps/dashboard/app/components/agent-task-draft-model.ts`, `apps/dashboard/app/components/agent-task-draft-model.test.ts` (và `generation-api.test.ts`, `generation-dashboard.test.ts` vào graph).
- hgraph check: `8 graph, 555 file source — Không có vấn đề.` `hgraph check --changed`: exit 1 chỉ do false positive tiền tố `auto-at-ui/` (đối chiếu `hgraph which` -> vision-dashboard).
- `agent-task-draft` chưa thêm file FE (graph đó là phía BE; phase 16 xem xét).

## Dọn dẹp
Dev server của wrapper đã dừng (không còn LISTEN 3107; node còn lại là tiến trình ngoài của dự án khác). Không commit. Không sửa Python. File tạm ở scratchpad (ngoài repo); `workers/playwright/test-results/` là thư mục bị gitignore.
