STATUS: PASS

# Leader r1 — phase 07 (spike)

VERDICT: PASS (không BLOCKING). Có 1 khối NEEDS_USER_INPUT không chặn phase 08, nên hỏi user trước phase 13.
CONVENTION: AGENTS.md, docs/code-standards.md — spike không đổi code nên không có mục nào bị lệch.
GRAPH: không có file mới/đổi nguồn; git status trước = sau.

## Kiểm bằng chứng
- Script `spike_handoff.py` gọi thật `build_vision_handoff(scope, {"operations","locators"})` với `VisualOperation`/`VisualLocatorEvidence.model_validate` từ payload SELECT (json_agg theo sequence). Đầu vào đúng hình dạng; kết luận "mỗi action thành nhánh rời" không do dựng sai. Chỉ có SELECT (psql -c qua docker exec), không INSERT/UPDATE/DELETE.
- (a) Mẫu `login-success` 247d99b1: step 1 operation_ids = 3 id (type, type, click), step 2 rỗng `agent_done`; locator = 3 hàng `verified|role` ("Tên đăng nhập", "Mật khẩu", "Đăng nhập"). Khớp báo cáo (mục 1, 2, 6).
- (b) Mục 3: `grep -rlaF SPIKE-` trong trace giải nén: có trong `0-trace.trace`, `test.trace`, `resources/src@*.txt` của cả hai test. Config spec `trace/video/screenshot 'on'`, `serviceWorkers:'block'`, `--reporter=line` khớp `execute.ts:259-263`. Đúng.
- (c) Mục 4: `outbox_events` = 275|275; `docker-compose.yml:199` `DEFAULT_NAMESPACE_RETENTION: 1d`; `execution.py:62` `retain_days` mặc định 30; `temporal_worker.py:106-132` có `artifact.retention.failed` ở `except` ngoài cùng; log worker còn dòng này (2 lần trong 400 dòng cuối). Đúng.
  Bổ sung (báo cáo chưa nói rõ): `ExpireArtifacts.execute` (`application/artifact_retention.py:25-30`) bắt lỗi từng artifact và khi đó log `retention.completed` với failed_count. Vậy `retention.failed` là ngoại lệ NGOÀI vòng lặp (phiên/`list_expired`/dựng store): cả lô thất bại, kể cả artifact `s3://`. Cục bộ KHÔNG artifact nào được xoá, nặng hơn báo cáo viết. Nhãn "không kiểm được" vẫn đúng.
- Phạm vi: `git status --short` hiện 48 dòng, `diff` với `git-status-after.txt` = 0. Script chỉ ở `.pytest-artifacts/phase-07/`. `docker ps`: chỉ stack sẵn có; không thấy tiến trình spike. Lưu ý: status không bắt được sửa thêm trong file đã `M` từ trước; không có dấu hiệu phase 07 làm vậy.

## Phạm vi suy rộng
- Mục 1, 2, 6 chỉ đo trên fixture `task-ui`/benchmark (trang đơn giản, nhãn tiếng Việt, `role` luôn verified, `dom_path`=0). FE thật (phase 05) có thể có `dom_path`/`ephemeral_locator`; phase 11/16 đã có ca này nên đủ.
- Mục 3 chỉ đo trang `data:`, Playwright 1.50.1, `fill`; kết luận "trace chứa params action" là chung, đáng tin.
- Mục 5 dựa đọc code, không có dữ liệu đủ tuổi (đã nói).
- "Không ESCALATE": đúng về kỹ thuật (thiết kế không đổi). Về phạm vi chấp thuận của user thì chưa chắc, xem dưới.

## NEEDS_USER_INPUT (không chặn; hỏi trước phase 13)
Q10 user chốt "chấp nhận lưu nguyên văn ở nơi 1-5 và 8"; nơi 9 (artifact run) lúc đó "chưa kiểm chứng" nên không nằm trong phần user chấp nhận. Spike xác nhận nơi 9 chứa giá trị: trace/DOM snapshot (kể cả giá trị ô mật khẩu), screenshot, mọi test kể cả pass, giữ 30 ngày và cục bộ hiện không bị xoá.
```
NEEDS_USER_INPUT
- câu hỏi: Q10 (phương án A) chưa bao gồm artifact của run (trace, snapshot DOM, screenshot, video; spike xác nhận chứa nguyên văn giá trị gõ, kể cả mật khẩu, mặc định bật cả khi pass, giữ 30 ngày, job xoá đang lỗi cục bộ). Chấp nhận mở rộng Q10 sang nơi 9 không?
- phương án: (A) chấp nhận, ghi nơi 9 vào đoạn ngoại lệ ADR-002 và phase 16 quét trace; (B) với test case có giá trị test buộc trace/video/screenshot = retain-on-failure hoặc tắt (nặng hơn, ảnh hưởng chẩn đoán); (C) chấp nhận A nhưng giới hạn quyền xem artifact loại này.
- khuyến nghị: A, vì là tài khoản dùng một lần user đã chọn; cần ghi rõ và sửa job retention (việc riêng).
```

## Đủ tiêu chí xong
1. 6 mục có trả lời + bằng chứng: đạt. 2. Mọi giả định đã gắn nhãn: đạt. 3. Không ESCALATE theo tiêu chí kỹ thuật; NEEDS_USER_INPUT ở trên. 4. git status không đổi: đạt.

## File phase cần sửa (PM làm sau)
- phase-08-agent-task-trace.md — dòng 29 (mã lý do từ chối) chưa nêu: bỏ op `setup`; bỏ action không có operation (skipped), xử lý `wait completed`; từ chối step `worker_result_mismatch` và op `failed|rejected`. Thêm test các ca này.
- phase-13-review-boundary-adr002-guards.md — dòng 26, 43 còn điều kiện "nếu phase 07 thấy": đổi thành bắt buộc loại excerpt `playwright-output` (xét thêm `worker-result`); ghi nơi 9 và job retention lỗi vào đoạn ADR-002; phụ thuộc kết quả NEEDS_USER_INPUT.
- phase-16-end-to-end-fixture.md — thêm ca quét trace/screenshot thật bằng giá trị mẫu (AC3).
- docs/adr/047 — chuyển nhãn nơi 4, 5, 9, 10, giả định 2 theo bảng tổng hợp.
- phase-11: không cần sửa.
- Ngoài plan: điều tra `artifact.retention.failed` (lỗi cả lô).

## OPTIONAL
- Báo cáo mục 4c: ghi rõ lỗi nằm ngoài vòng lặp nên cả s3 cũng không được xoá.
- Mục 3: ghi giới hạn (một phiên bản Playwright, trang `data:`).

EVIDENCE
- `git status --short | diff - git-status-after.txt` -> exit 0; `docker ps` -> chỉ stack sẵn có.
- SELECT phiên 247d99b1 -> 3 locator verified|role; step 1 có 3 operation_ids.
- `SELECT count(*),count(published_at) FROM outbox_events` -> 275|275.
- grep `SPIKE-` trace giải nén -> 3 file mỗi test; config spec khớp execute.ts:259-263.
