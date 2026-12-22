STATUS: PASS

# Phase 06 — leader review r2 (chỉ delta)

VERDICT: PASS
CONVENTION: AGENTS.md, ADR-001/002/004 — khớp; ngoại lệ ADR-002 nay liệt kê đủ nơi lưu theo Q10 = A.
GRAPH: không áp dụng (chỉ tài liệu).

## 1. BLOCKING r1 đã sửa đúng
Bảng 12 nơi (docs/adr/047-...md:149-162) đối chiếu source, đều đúng nội dung:
- #3 `application/runs.py:86-97` (`run.request = request`), `models.py:560` (`request` JSONB), `repositories.py:401` (`request.model_dump`): đúng.
- #4 `generation.py:328-340`, `runs.py:140-152` (payload có `request`), `models.py:671-681`, `repositories.py:541-546` (`mark_published` chỉ đặt `published_at`): đúng; "không thấy mã xoá" ghi rõ là đọc code, retention thực: chưa kiểm chứng.
- #5 `temporal.py:129-141` (`RunWorkflowInput(request=request)`), `definitions.py:12-20`, `temporal.py:42-45`: đúng; retention history ghi "chưa kiểm chứng, B0".
- #6 `runners.py:38,65` (body = model_dump), `server.ts` chỉ log id/trạng thái: đúng.
- #7 `execute.ts:212,235,259,313`: đúng. #8 `routes/runs.py:77,215-219`, `routes/generation.py:63,137`: đúng.
- #9 `execute.ts:300-304`, `execution.py:53-62`: đúng; ghi rõ "chưa kiểm chứng nội dung, B0".
- #10 `evidence.py:24,70-90` (`playwright-output` đi qua `redact_value` rồi tới excerpt): đúng; ghi "phụ thuộc dòng 9, B0".
- #11 `generation.py:289-312` (chỉ chặn khi có `vision_handoff_id`, nhúng nguyên source): đúng. #12 `routes/runs.py:306-345` ("Approved source" nhúng vào request sinh): đúng.
Các mục chưa kiểm chứng (retention outbox/Temporal, nội dung artifact, excerpt) đều được ghi nhãn "chưa kiểm chứng" và giao B0 (:447). Không khẳng định sai nào.

## 2. Nhất quán
AC3 (:227-234), data flow (:305-320, GHI #1/#2 khớp bỏ bảng trace), Constraints (:199-203), đoạn ngoại lệ ADR-002 (:174-185), B6 (:453), Rủi ro (:482-483), Câu hỏi mở (:496-509) đều khớp bảng và Q10 = A (user-answers-r1.md dòng Q10). grep "tuỳ Q10" không còn; không có phase che source (B0-B9 giữ nguyên, phase 17 chỉ nằm trong pm-r3 như phương án đã loại). Không còn `agent_trace_id`/`agent_task_traces` trong ADR; chỉ số "giống nhau của vết" đã bỏ (:374).

## 3. Guard `credentials_in_source`
Là hệ quả cần thiết của cam kết đã có "không gửi tới model" (ADR-002:16-20), không phải quyết định nghiệp vụ mới: hai đường nơi 11, 12 nhúng nguyên source vào request sinh, nếu không chặn thì ngoại lệ vi phạm chính ADR-002; cơ chế chặn cùng kiểu `generation.py:290-294`. Hơn nữa Q10 = A của user ghi rõ "chặn đường gửi source có tài khoản tới model". Không cần hỏi thêm. Hệ quả hành vi (draft loại này không có "sửa tự do bằng model", chỉ sinh lại từ phiên) được ADR nêu rõ ở :163-165.

## 4. Hai trích dẫn lệch dòng
Tự `grep -n` lại: `application/vision.py:93` có `intent_hash = hashlib...`; `vision_handoff.py:67` `if any(step.input_reference...` và `:68` `reason = "input_binding_required"`. PM đúng, r1 của tôi sai (đọc lệch 1 dòng khi dùng `sed`). Rút lại ghi chú đó. (`execution.py:14` -> 15 PM đã sửa.)

## 5. Phạm vi và mâu thuẫn mới
File untracked mới và tracked đổi sau 17:20: chỉ `docs/adr/047-...md`, `reports/phase-06/*`, `phase-06-design-...md` (file plan của chính phase). Không source/test/contract/ADR khác. (`find` toàn repo quá chậm trên Windows, dùng `git ls-files` + `stat`.) Không thấy mâu thuẫn nội tại mới.

## BLOCKING
Không có.

## OPTIONAL (không chặn)
- ADR bảng nơi 10 (excerpt artifact tới model) và đoạn ngoại lệ ADR-002 nói "theo kết quả B0" nhưng chưa nêu mặc định nếu B0 thấy giá trị gõ nằm trong `playwright-output`. Gợi ý ghi sẵn: khi đó loại excerpt của run đó khỏi evidence gửi model (cùng tinh thần guard 11-12), để cam kết "không gửi tới model" không tuỳ kết quả đo. Quyết định này user nên thấy khi duyệt ADR.

## EVIDENCE
- `grep -n` vision.py / vision_handoff.py; `sed -n` các đoạn source ở mục 1; `grep -n` ADR (credentials_in_source, Q10, agent_trace_id); `git status --short`; `git ls-files -m/-o` + `stat` so mtime. Không chạy test (phase tài liệu). Không mở tiến trình.
