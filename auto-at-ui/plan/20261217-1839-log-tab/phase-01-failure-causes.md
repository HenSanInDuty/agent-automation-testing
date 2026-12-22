---
phase: 1
title: "Nguyên nhân hỏng từ DB"
status: completed
priority: P1
owner: fe-developer
qa: required
dependencies: []
---

## Mục tiêu

Khi một phiên vision hoặc một run hỏng, trang hiện nguyên nhân bằng câu chữ rõ, lấy từ dữ liệu đã có trong DB, không phụ thuộc log hay ClickHouse.

Hiện trạng đã đo (2026-12-17, `select distinct safe_failure_reason from visual_exploration_sessions`): 41 giá trị khác nhau. 13 giá trị chưa có câu chữ trong `failureMessages` (9 mã và 4 chuỗi tự do cũ; đã kiểm từng mã không có trong `:73-134`) (`apps/dashboard/app/components/vision-provider-model.ts:73-134`), và nơi hiển thị lý do dừng của phiên quay về câu chung (`vision-live-screen.tsx:65`: "Exploration stopped. Check the exploration report for the reason."). Các mã chưa dịch: `capture_or_action_failed`, `download_unsupported`, `observed`, `operation_unavailable`, `settle_timeout`, `state_changed_during_prepare`, `unsafe_replay` (17 phiên), `visual_exploration_unavailable` (13 phiên), `worker_result_mismatch`, và 4 chuỗi tự do cũ: "vision model is unavailable", "vision model returned an invalid action", "vision model returned an invalid candidate batch", "visual exploration is unavailable". Chạy lại câu SELECT khi cook vì tập giá trị có thể đã đổi.

Run: DB có 273 run `failed` và 43 `errored`. Chưa biết `test_runs.result` và trang `/runs/[id]` giữ và hiện nguyên nhân thế nào (`runs/[id]/page.tsx:94` tính `failed`; `run-api.ts:11` có kiểu `RunReportFailure {stage, location, message, evidence_references}`). Bước 1 điều tra trước khi sửa.

## Database Impact

Không đụng. Chỉ SELECT (`visual_exploration_sessions.safe_failure_reason`, `test_runs.status`, `test_runs.result`).

## File liên quan

Sửa:
- `apps/dashboard/app/components/vision-provider-model.ts` — **bản đồ riêng** `sessionStopMessages` cho lý do dừng của phiên (chứa 13 mã chưa dịch, đặt câu cho đúng ngữ cảnh "Exploration stopped ...") và hàm mới `visionStopMessage(code)`: tra `sessionStopMessages`, rồi `failureMessages`, rồi mã đã định dạng (mẫu `:155`: `reason.replaceAll("_", " ").slice(0, 80)`). **Không thêm vào `failureMessages`**: bản đồ đó còn được dùng ở `vision-live-screen.tsx:87` (`latest.outcome_code`), `vision-provider-model.ts:155` (`blockedReasonMessage`), `vision-dashboard.tsx:39` (`error.code`), `vision-progress-timeline-model.ts:105` (`visionFailureLine`), nên thêm câu "Exploration stopped..." vào đó sẽ hiện sai ngữ cảnh (đặc biệt `observed` là trạng thái cạnh ở `application/vision_events.py:250`, không phải lý do hỏng: không viết câu dừng cho nó, dùng mã đã định dạng). `visionFailureMessage` (`:136`) giữ nguyên chữ ký và hành vi.
- `apps/dashboard/app/components/vision-provider-model.test.ts` — test mới.
- `apps/dashboard/app/components/vision-live-screen.tsx` (cây bẩn, +40 dòng: đọc `git diff`) — `:65` dùng `visionStopMessage` thay câu chung. Cùng đọc `vision-result-summary.tsx:30` và `vision-task-assessment-model.ts:55` (`completionNote` nhận hàm mô tả làm tham số): nếu chúng đang trả `undefined` cho mã lạ trong khi phiên có `safe_failure_reason`, truyền `visionStopMessage` vào đó (sửa chỗ truyền ở `vision-session-detail.tsx` thuộc phase 5: ghi lại kết luận trong `run-investigation.md` để phase 5 làm; phase này chỉ sửa nếu chữ ký cho phép mà không đụng file của phase 5).

Có điều kiện (chỉ sau bước 1, theo kết luận điều tra):
- `apps/dashboard/app/runs/[id]/page.tsx`, `apps/dashboard/app/run-api.ts` (+ `run-api.test.ts`) — chỉ khi nguyên nhân run có trong API mà chưa hiện.

Không đụng: `vision-session-detail.tsx` (thuộc phase 5), `vision-progress-timeline*` (timeline giữ nguyên hành vi, không hiện câu mới), backend.

Ghi báo cáo điều tra ở `reports/phase-01/run-investigation.md`.

## Luồng dữ liệu của phase này

`visual_exploration_sessions.safe_failure_reason` (hoặc `result.completion_reason`, hoặc `progress.metadata.reason_code`) → `VisionSessionDetail` tính `completionReason` (`vision-session-detail.tsx:29-30`) → `visionStopMessage` → `VisionLiveScreen` (`:65`), và `VisionResultSummary` nếu kết luận ở trên cho phép. Không có luồng mới và không có request mới.

## Convention áp dụng

- `AGENTS.md` mục "Code organization rules" (thay đổi hành vi kèm test) và "Required checks before helping". Dashboard chưa có luật UI riêng (`docs/code-standards.md` chỉ là mục lục); câu chữ UI là tiếng Anh inline như toàn màn Vision.
- Câu chữ phải mô tả đúng việc đã xảy ra: đọc mã backend phát ra từng giá trị (grep giá trị trong `apps/control-plane/` và `workers/playwright/src/`) trước khi viết, không đoán nghĩa từ tên. Theo mẫu các câu hiện có: nói điều gì đã xảy ra, điều gì còn dùng được, và việc nên làm tiếp (ví dụ "Reload to try again").

## Graph liên quan

- Đọc trước: `docs/graphs/vision-dashboard.md`; `hgraph brief apps/dashboard/app/components/vision-provider-model.ts`.
- Sau: nếu không thêm/xoá file thì không cần `hgraph sync`; chạy `hgraph check` và đọc exit code trực tiếp.
- `runs/[id]/page.tsx` chưa thuộc graph nào: không tự tạo graph mới ở phase này.

## Các bước thực hiện

1. **Điều tra run (không sửa).** Đọc `runs/[id]/page.tsx`, `run-api.ts`, và (chỉ đọc) API/model backend của run để biết: với một run `failed` và một run `errored`, nguyên nhân hiện ở đâu (`RunReport.failures`, `activities`, `artifacts`) và trang hiện đã hiện chưa. Lấy 3 run `failed` và 2 `errored` thật bằng SELECT (không ghi) và xem API trả gì. Ghi kết luận vào `reports/phase-01/run-investigation.md` thành một trong ba: (a) đã hiện đủ, không đổi; (b) có trong API nhưng chưa hiện: thêm hiển thị; (c) không lưu hoặc phải đổi cấu trúc lưu: **dừng**, ghi `NEEDS_USER_INPUT`.
2. Chạy `select distinct safe_failure_reason` để lấy tập giá trị hiện tại; với mỗi giá trị chưa dịch, tìm nơi backend phát ra nó và viết câu chữ.
3. Thêm câu chữ vào `failureMessages`; chuỗi tự do cũ ánh xạ về câu chữ tương ứng (so khớp đúng chuỗi, không so khớp mờ).
4. Thêm hàm trả câu chữ hoặc mã đã định dạng; thay chỗ dùng ở `vision-live-screen.tsx:65`. Kiểm `vision-result-summary.tsx:30` và `vision-task-assessment-model.ts:54` vẫn nhận cùng kết quả cho mã đã dịch.
5. Nếu bước 1 ra (b): thêm hiển thị nguyên nhân run vào trang run, tái dùng thành phần có sẵn (`Notice`, `Section`).
6. Test, tsc, eslint, hgraph check.

## Unit test phải viết

- `vision-provider-model.test.ts`: mỗi giá trị `safe_failure_reason` hiện có trong DB cho `visionStopMessage` ra câu chữ không rỗng (danh sách cố định trong test, kèm comment nguồn là câu SELECT và ngày); 4 chuỗi tự do cũ ánh xạ đúng (so khớp nguyên chuỗi); mã lạ cho ra mã đã định dạng (không phải câu chung, không ném lỗi, cắt ở 80 ký tự); biên: `""`, chuỗi toàn khoảng trắng, chuỗi tiếng Việt có dấu, chuỗi 10 000 ký tự, mã có `_` liên tiếp, hoa/thường lẫn; `null`/`undefined` trả `undefined`. **Hồi quy:** snapshot kết quả của `visionFailureMessage` cho mọi khoá của `failureMessages` lấy từ HEAD trước khi sửa (lưu vào test) và khẳng định không đổi; `failureMessages` không có khoá mới.
- Nếu có thay đổi ở trang run: test model/hàm thuần tương ứng (dashboard chỉ chạy `node --test` trên file `.ts`).
- Lệnh: trong `apps/dashboard`: `npm test`, `npx tsc --noEmit`, `npx eslint .`. Baseline trước plan: 249 pass, tsc exit 0, eslint exit 0.

## Tiêu chí xong (checklist)

- [ ] `reports/phase-01/run-investigation.md` có kết luận (a), (b) hoặc (c) kèm bằng chứng (lệnh đã chạy, kết quả thật).
- [ ] Mọi giá trị `safe_failure_reason` đang có trong DB hiện câu chữ rõ (bảng mã → nơi backend phát ra có `file:dòng` trong `run-investigation.md`); mã lạ hiện mã đã định dạng.
- [ ] Không còn câu "Check the exploration report for the reason" cho phiên có `safe_failure_reason`.
- [ ] Run hỏng hiện nguyên nhân (theo kết luận điều tra) hoặc có ghi vì sao không cần đổi.
- [ ] `npm test`, `tsc`, `eslint` sạch; `hgraph check` exit 0.

QA (bắt buộc): chạy dashboard với dữ liệu thật hoặc fixture của harness; chụp ảnh trang phiên hỏng cho ít nhất 4 nhóm mã (đã dịch cũ, mới dịch, chuỗi tự do cũ, mã lạ giả bằng mock), cả sáng và tối; trang run `failed` và `errored`. Mỗi ảnh phải mở xem. Dùng mock `/auth/me` như phase 5 của plan log-redesign và harness :3108 với `page.route` giả `GET /vision/explorations/{id}` và `/runs/{id}` (không cần stack); SELECT lấy 3 run `failed` và 2 `errored` cần Postgres của stack: phiên chính xuất kết quả ra file `reports/phase-01/sql-samples.txt` trước khi giao QA.

## Rủi ro & tín hiệu nhận biết hỏng

- Viết sai nghĩa của một mã (đoán từ tên) làm người dùng hiểu sai nguyên nhân. Tín hiệu: câu chữ không khớp mã backend phát ra; leader đối chiếu từng mã với nơi phát.
- Hàm mới đổi kết quả cho mã đã dịch: test hồi quy ở trên.
- Phiên `completed` hay `cancelled` bị hiện như lỗi: chỉ hiện khi `stopped` như cũ (`vision-live-screen.tsx:65`); phiên có task assessment không được hiện giọng lỗi (`vision-session-detail.tsx:26-28`).
- Điều tra run (c) làm phase phình: dừng và hỏi user, không tự đổi cấu trúc lưu.
