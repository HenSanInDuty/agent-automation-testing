STATUS: FAIL

# Phase 06 — leader review r1 (thiết kế ADR-047)

VERDICT: FAIL (1 BLOCKING, sửa văn bản ADR, nhỏ)
CONVENTION: AGENTS.md, ADR-001/002/004/046 — khớp về nguyên tắc (model không verdict, không tự chạy/thay suite, business_outcome unverified, selector do code dựng). Lệch duy nhất: BLOCKING bên dưới (ngoại lệ ADR-002 liệt kê thiếu một nơi lưu giá trị).
GRAPH: không chạy hgraph (phase chỉ tài liệu, không file code mới); không có file mới cần vào graph. ADR nêu graph `agent-task-draft` lập ở giai đoạn code.

## BLOCKING
- docs/adr/047-assessment-to-playwright-draft.md:142-143 (kéo theo :172, :197 AC3, :150-157 đoạn sửa ADR-002) — khẳng định giá trị test "nằm ở `generated_test_drafts.playwright_test_source` và, sau duyệt, `test_cases.specification`, tức hai nơi mà hiện tại đã chứa source" là thiếu/sai về hệ thống. `DecideGeneratedDraft` truyền source vào `runner_config` của `CreateRun` (`application/generation.py:328-340`); `CreateRun` dựng `TestExecutionRequest` (`application/runs.py:86-95`) và ghi nguyên `request.model_dump(mode="json")` vào `payload` của `OutboxEvent` `test.run.requested` (`application/runs.py:140-152`), tức bảng `outbox_events`. Vậy giá trị tài khoản literal còn nằm ở payload outbox (và suy ra ở workflow/worker workspace). Kịch bản hỏng: AC3 "test quét theo mẫu: giá trị chỉ ở source của draft và test case" sai ngay ca đầu (outbox có chuỗi), hoặc người viết test bỏ sót; đoạn ngoại lệ ADR-002 user sẽ duyệt ở B6 liệt kê thiếu nơi lưu, nên user quyết định trên mô tả không đầy đủ. Sửa: liệt kê đủ nơi lưu (draft, test case, `outbox_events.payload` của run, và nơi B0 phải xác định thêm: workflow history, workspace tạm worker), cập nhật AC3 và nội dung ngoại lệ ADR-002; hoặc nêu rõ phải che source trong payload outbox ở phase code và chi phí của nó.

## OPTIONAL / ghi chú (không chặn)
- Sai dòng nhỏ: `execution.py:14` (ADR :85, :170 dùng cho `process`; dòng đúng là 15); `application/vision.py:93` thực tế 92; `vision_handoff.py:67-68` thực tế 66-67.
- ADR :173-174 (Constraints) nói cờ cần cho "submit/gõ tài khoản", còn :143-144 và :244 từ chối MỌI bước `type` khi project không bật cờ (kể cả ô tìm kiếm). Thống nhất cách nói.
- Over-engineering (ponytail, áp cho thiết kế), chỉ shrink, không có delete:/yagni: nên không FAIL vì mục này:
  - docs/adr/047-...md:97-101,265,320: shrink: bảng `agent_task_traces` + migration + cột `agent_trace_id`. Có thể dùng khoá (session_id, content_hash) và giữ vết trong draft/provenance bất biến; chỉ giữ bảng nếu B0 chứng minh cần dùng lại giữa nhiều lần yêu cầu hoặc sau retention.
  - :332-333: shrink: chỉ số "mức giống nhau của vết" ngoài tỉ lệ đồng thuận; bản đầu chỉ cần đồng thuận.
  - :402-413: shrink: B2 tách phase riêng; có thể gộp vào B7.

## Kiểm theo yêu cầu
1. Trích dẫn: đã đối chiếu source cho toàn bộ trích dẫn dùng để kết luận, nội dung đúng. Đã mở: `vision_agent_loop.py:475`, `vision_unit_of_work.py:162-170`, `vision_handoff.py:14-38,52-55,66-67`, `contracts/vision.py:214-233,370-394,494-496`, `vision_source_renderer.py:62-67,86-93,127-133`, `contracts/generation.py:116-134`, `execution.py:53-62,78-86`, `execute.ts:266-283`, `vision-operations.ts:586-588,757-759,907-914`, `authorization.py:21-70,105-116`, ADR-004:36-43, `routes/generation.py:88-90,154-177 (không audit),211-228,348-352`, `generation.py:60-76,108-135 (actor="system" :115),242-262,286-296,313-364`, `models.py:127-129,507-530,542-549,580-585,620-630`, `config.py:98`, `routes/runs.py:294-308`, `stability.py:23,136-147`, `vision_conclusion.py:52`, `vision_task_assessment.py`, ADR-002:14-21, ADR-046:172. Số r4 khớp plan.md:57 và phase-04/runner-r1.md. Không có khẳng định sai nào ngoài BLOCKING.
2. Tiêu chí xong 1: đủ (contract 4 trường + AC, business flow, data flow, dùng lại/mới, nhiều phiên và mâu thuẫn "không đa số thắng", ranh giới duyệt, phase B0-B9 có outcome/owner/qa + graph), trừ chỗ BLOCKING ở data flow/redaction. Tiêu chí 2 đạt (NEEDS_USER_INPUT ở r1, user đã trả lời). Tiêu chí 3 đạt trừ BLOCKING.
3. Khớp 9 quyết định: Q1-Q9 phản ánh đúng user-answers-r1.md (bảng :124-134 và các mục liên quan). Không có quyết định nghiệp vụ tự thêm ngoài hai lựa chọn PM tự khai:
   - Giá trị do người yêu cầu nhập trong request tạo draft: gần như hệ quả bắt buộc của Q1-A (literal) + Q5-A (không trích từ task) + loại "người duyệt điền". Nhưng nó quyết định ai gõ tài khoản và tài khoản đi qua HTTP body của control plane, tức điểm bảo mật/nghiệp vụ. Đánh giá: lựa chọn dẫn xuất chấp nhận được NẾU user duyệt tường minh; ADR đã gắn cờ (:136-138, :440, :452-455). Khuyến nghị phiên chính hỏi riêng điểm này khi xin duyệt, không gộp vào "duyệt toàn bộ".
   - Dựng đồng bộ một transaction, không outbox: lựa chọn kỹ thuật hợp lệ. ADR-001/002 không bắt buộc outbox cho draft (grep outbox không có trong hai ADR); outbox hiện phục vụ việc bất đồng bộ/kích hoạt workflow (`docs/architecture-implementation.md:204,245`; `generation.py:123-133` vì có gọi model). Đường mới không gọi model và vẫn đi đường duyệt cũ (có outbox khi tạo run).
4. Kiến trúc: không vi phạm. Assessment advisory, `business_outcome=unverified`, selector do renderer xác định từ locator verified, không tự duyệt/chạy (AC4), contract runner không đổi. Không thấy mâu thuẫn nội tại ngoài ghi chú ở trên.
5. Phạm vi: file mới chỉ `docs/adr/047-...md` và `plan/.../reports/phase-06/*` (cùng các untracked cũ của phase 02-04). Mtime file tracked đã sửa: sau 17:20 chỉ có `docs/adr/047` (17:49), reports/phase-06, `phase-06-...md` (17:49); `plan.md`/phase-04 là 17:15, trước mốc. Không source/test/contract/ADR khác bị sửa trong phase 06. (`find` toàn repo quá chậm trên Windows nên dùng `git ls-files` + `stat`.)

## EVIDENCE
- `git status --short`, `git diff --stat` (28 file modified, đều là thay đổi phase 02-04 có từ trước), `git ls-files -m/-o` + `stat` so mtime; `sed -n` các đoạn source nêu ở mục 1; `application/runs.py:84-152` xác nhận payload outbox chứa `request` có `runner_config`.
- Không chạy test/lint (phase chỉ tài liệu). Không mở tiến trình/stack nào.
