STATUS: PASS (AC 2, 3, 4, 5, 6, 7, 8a, 8b, 8c đạt có bằng chứng; AC10 đạt phần lane triage/report và log ClickHouse, phiên vision v4 sống không chạy được và không tính FAIL)

QA VERDICT: PASS
GRAPH: `hgraph check` (không `--changed`, theo plan) exit 0: "12 graph, 775 file source / Không có vấn đề". `hgraph which` xác nhận `run_dispatch.py`, `test_run_dispatch.py` (run-dispatch), `test_outbox_claim.py`, `test_qa_p01_outbox_claim.py` (vision-exploration) đã trong graph. `--changed` không chạy (dương tính giả đã biết trên cây chưa commit).
Đã test: 115 phép khẳng định của bản chạy cuối từng AC (preflight 13, ac2 14, ac3 10, ac4 16, ac5 7, ac6 17, ac7 16, ac8a 6, ac8b 5, ac8c 6, ac10 5) — pass 115 / fail 0
FAIL: không có (các FAIL ở lần chạy đầu của ac4/5/6/7/8a trong `evidence/summary.txt` đều do script, đã sửa và chạy lại xanh).

Tài liệu: `qa/phase-04/test-cases.md`, `qa/phase-04/test-report.md` (bảng AC, bằng chứng file:dòng, bất thường, chưa test được), `qa/phase-04/run-live.sh`, `qa/phase-04/evidence/*.txt`.

## Số liệu chính
- AC2: run nhanh 1,58 s (< 10 s), attempts=1, published_at đặt, 1 dispatch + 1 completed; hai payload baseline cùng verdict và cùng dãy event `workflow` như `verdict-baseline.md` (`ac2.txt:104-129`).
- AC3: cap 2 cho max_overlap = 2 (6 run, 7,3 đến 8,0 s), cap 6 cho max_overlap = 6, cap trả về mặc định (`ac3.txt:46-98`).
- AC4: 3 attempt, outbox attempts=3, last_error=RunnerUnavailableError, run errored `runner_unavailable`; khoảng cách 6,05 s và 7,04 s = 5,0 s (thời gian một lần thử tới runner đã dừng) + 1 s/2 s backoff + poll <= 0,05 s; lần 3 được nhận 0,03 s sau next_attempt_at. Runner trả `failed` thì attempts=1 (`ac4.txt:36-78,113-115`).
- AC5: request lệch run → 0 retry, `dispatch_rejected`, published_at đặt (`ac5.txt:47,61-68`); RunStateError chỉ ở đơn vị theo plan.
- AC6: tuổi >= 1201 s (có và không có `requested_at`) → `dispatch_deadline_exceeded`, không gửi; tuổi 1198,7/1198,8 s → vẫn gửi và `passed` (`ac6.txt:139-162`).
- AC7: hủy chưa nhận và hủy khi đang chạy đều đúng, `/cancel` tới Playwright đúng run_id, hủy hai lần cùng key = 200 (`ac7.txt`).
- AC8a: mốc kill `14:40:08.718` (DB), published_at `14:41:30.019`: 81,3 s <= bound 116,6 s (60 + 30 + 26,6); attempts=2, 1 completed, version=2. 8b: dòng `dead` được nhận lại 0,4 s sau lease, attempts=2. 8c: chỉ `complete`, 1 completed, Playwright 1 lần (`ac8a.txt:20-79`, `ac8b.txt`, `ac8c.txt`).
- AC10: triage + run_report của run failed đều published; ClickHouse có 54 dòng worker trong 10 phút và đúng 2 `run.retry` của run AC4 (`ac10.txt:22-85`).

## Đánh giá các sửa script của phiên chính
1. `true/false` thay `t/f`: chỉ là định dạng in; hợp lý.
2. `result IS NULL OR result::text='null'`: hợp lý và không che lỗi; `repositories.py:412` lưu JSON null cho mọi run chưa có kết quả từ trước; ý nghĩa "không có kết quả giả" còn được chứng minh bằng `result->>'status'` rỗng và không có event `completed`.
3. AC4 `gap >= T + backoff - 0.5` + poll <= 1,5 s: hợp lý. Chỗ yếu: chỉ chặn dưới và T chỉ đo trực tiếp ở lần 3 (5,01 s), lần 1-2 là suy ra; nhưng `next_attempt_at` của dòng outbox (40.824) bằng lúc lần 2 thất bại + 2 s và lần 3 bắt đầu sau đó 0,03 s, nên backoff 2 s được kiểm chứng; backoff 1 s dựa trên gap 6,05 s = 5,0 + 1 + 0,05.
4. AC6 dùng 1198 s: hợp lý; không có bằng chứng sống đúng 1199 s (chỉ đơn vị `test_run_dispatch.py:614,626`).
Không có sửa nào làm yếu tiêu chí sản phẩm.

## Bất thường (không FAIL)
- AC7b attempts=2: sau hủy, Playwright dừng run, lần gửi thứ nhất lỗi (không có kết quả) → `RunnerUnavailableError` → retry sau 1 s → lần 2 thấy run `cancelled` → chỉ `complete`; Playwright chỉ accept 1 `/execute`. Hệ quả: đường "kết quả muộn không ghi đè" không được kích hoạt ở lần chạy sống (chỉ đơn vị); có một vòng retry thừa và hai log WARNING cho run bị hủy chủ ý (`ac7.txt:70-119`).
- AC8c: log `run.retry` ("sau lỗi hạ tầng") xuất hiện khi nhận lại run đã passed, do chỉ dựa vào `attempt > 1` (`run_dispatch.py:147-156`); nhiễu log.
- AC4: mỗi lần thử tới runner đã dừng tốn ~5 s (client HTTP) nên run errored sau ~18 s.
- AC8a: Playwright chạy trùng (2 `accepted`), nợ có sẵn theo plan.

## Chưa test được
- Phiên vision v4 sống (AC10): điều kiện đủ nhưng cần người lái dashboard và gọi model qua bridge (tốn phí); ghi "không chạy được", không tính FAIL. Phủ gián tiếp: 701 event vision qua lane, 0 chưa publish; test đơn vị phase 3.
- Test lane (skipped = 0) không chạy lại ở phase này (không docker/fixture); dựa vào phase 3, phase 7 sẽ chạy lại.
- AC5 RunStateError sống, AC6 biên đúng 1199/1201 s sống, AC7b "kết quả muộn" sống: chỉ ở đơn vị.
- AC1, AC9, AC11, AC12, AC13: phase khác. Stress test: không cần (không thêm vòng lặp lớn/endpoint gọi dày).
