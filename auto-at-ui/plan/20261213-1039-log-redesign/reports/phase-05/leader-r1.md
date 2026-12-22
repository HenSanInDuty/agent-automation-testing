STATUS: PASS

VERDICT: PASS
CONVENTION: AGENTS.md + docs/code-standards.md (chỉ mục) — khớp: thay đổi hành vi kèm test, không thêm dependency/file mới.
GRAPH: hgraph check exit 0 ("10 graph, 746 file source — Không có vấn đề"); không có file mới. activity-timeline.tsx chưa thuộc graph nào từ trước (không do phase này).

BLOCKING: không có.

Checklist phase
- Dòng lý do hỏng: vision-progress-timeline.tsx:91 + visionFailureLine (model:~104); hai nơi dựng truyền prop (session-detail:110, vision-dashboard:389). Rỗng -> không hiện. OK.
- agent.step có nhãn (model:36), duration (model ~109), origin hai dạng (model ~115), 5 stage cũ còn nguyên nhãn. OK.
- Gom làm mới: nextRefresh (vision-operation-model.ts:146). Đã đi bộ các chuỗi: idle+request -> chạy ngay; request khi running -> pending, không chạy; finished -> nếu còn pending và <1s thì hẹn timer, timer -> chạy; request khi đã có timer thì không tạo timer thứ hai. Lượt chót KHÔNG bị nuốt (pending giữ tới khi chạy; refreshSelected chờ inflight rồi gọi lại, vision-dashboard.tsx:347-352). Sự kiện kết thúc luôn có lượt sau.
- Blob refcount (vision-live-screen.tsx:47-78): refs đếm theo key apiUrl|session|frame; chỉ revoke/abort khi refs=0; lỗi tải xoá khỏi Map; release idempotent; nhánh `denied` không revoke hai lần (objectUrl của nhánh saved luôn null). Ảnh "lần bấm cuối" không bị trắng do ảnh kia nhả. OK.
- Nhánh live (getVisionScreen, stream, canvas) giữ nguyên, objectUrl vẫn quản lý như cũ. Phần feat/agent-live-display trong vision-dashboard.tsx (projectSettingsRef, requestedSettings) không bị đụng; diff phase 5 chỉ là import, ref gom, requestRefresh, refreshSelected trả Promise, hai onActivity, failureReason.
- Chế độ dự phòng `after`: resumeAfter lọc NaN, rỗng -> undefined, trừ 10 s, gộp theo id. Route có `after` (routes/vision.py:665). OK.
- Nhãn polling: activity-timeline-model có "complete"; test có.
- Phiên cũ: stage cũ dựng được, origin cũ giữ host trong Code; test có.
- Tiêu chí "Một loạt sự kiện không quá một lượt/giây": đạt ở mức hàm + dashboard. Chưa đo request thực (để QA).

Ngoài phạm vi: activity-timeline.tsx 1 dòng `setConnection(live ? "polling" : "complete")` — CHẤP NHẬN: bước 6 không làm được nếu chỉ sửa model; thay đổi tối thiểu, đã báo, hoàn tác dễ. generation-api.test.ts không có test cho `after` (đã báo; optional).

OPTIONAL
- vision-dashboard.tsx:340-349: timer/closure giữ `refreshSelected` của lần render lúc hẹn; nếu apiUrl đổi trong đúng 1 s đó thì gọi bằng apiUrl cũ. Cực hiếm (apiUrl gần như cố định), không chặn.
- vision-progress-timeline.tsx:~255: `visionDurationLabel(item)` gọi hai lần mỗi dòng (rẻ). 
- visionFailureLine tính cả `cancelled` là hỏng và hiện Notice đỏ với "policy disabled" cho phiên người dùng tự huỷ (dev đã nêu, để user quyết). Cân nhắc tone khác cho cancelled.
- vision-live-screen.tsx:68: nếu ảnh gỡ ngay giữa lúc blob vừa resolve và microtask `.then` chưa chạy thì có thể tạo URL sau khi release (rò rỉ một URL, cửa sổ vi mô).

Ponytail over-engineering pass (không delete/yagni/stdlib/native/dependency):
- vision-operation-model.ts:146: keep — hàm thuần bắt buộc theo plan để test; 8 dòng, không thư viện debounce.
- vision-live-screen.tsx:54: keep — refcount Map ~25 dòng, đúng nhu cầu "không tải hai lần + thu hồi khi hết người dùng"; không thể dùng sẵn.
- vision-progress-timeline.tsx:216: keep — resumeAfter 4 dòng.
- vision-progress-timeline-model.ts:180-196: keep — tách hàm để test.
- vision-dashboard.tsx:334-348: keep — inflight/gate/timer cần để không nuốt lượt chót.
Không có finding FAIL.

EVIDENCE
- `node --experimental-strip-types --test` (apps/dashboard): tests 247, pass 247, fail 0.
- `tsc --noEmit`: exit 0.
- `eslint .`: exit 0, không output.
- `hgraph check` (auto-at-ui): exit 0, không vấn đề.
- Chưa kiểm bằng mắt: bố cục 400 px, đếm request 60 s, ảnh 4 loại phiên, hai SSE cùng phiên -> QA (dev đọc code: hai nhánh trace_version loại trừ nhau).
