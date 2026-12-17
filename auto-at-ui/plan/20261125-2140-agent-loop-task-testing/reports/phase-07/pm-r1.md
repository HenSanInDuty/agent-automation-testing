STATUS: DONE

# PM r1 — đưa kết quả spike phase 07 vào ADR-047 và các phase pending

Chỉ sửa tài liệu. Không có mâu thuẫn giữa spike và quyết định đã chốt, nên không có NEEDS_USER_INPUT. Đường dẫn dưới đây tính từ `auto-at-ui/`.

## File đã sửa

- `docs/adr/047-assessment-to-playwright-draft.md`
  - Đầu file: nhắc Q11 và phạm vi đo của spike (fixture `task-ui`, trang `data:`, Playwright 1.50.1).
  - "Thiếu" điểm 2, 3, 6: chuyển nhãn sang "đã kiểm chứng ở phase 07" kèm số liệu. Điểm 2 và 3 đúng (0/15 phiên có nhánh đủ chuỗi; 21/38 nhánh bị `input_binding_required`). Điểm 6 đúng cho nhãn tiếng Việt trên fixture, nhãn "Password" không kiểm được. Thêm ba quy tắc cho bộ dựng: bỏ `setup`, xử lý skipped và `wait completed`, từ chối `worker_result_mismatch` và op `failed|rejected|unknown`.
  - Bảng nơi lưu: nơi 4 (đúng, giữ lại, 275 hàng, cũ nhất 126 ngày); nơi 5 (24h cục bộ); nơi 9 (đúng, ghi phạm vi); nơi 10 (đúng có điều kiện, nay BẮT BUỘC loại `playwright-output` và xét `worker-result`).
  - Bảng "Quyết định của user": thêm dòng Q11 (quyết định, phương án B/C đã loại, hệ quả). Thêm đoạn Q11 sau đoạn Q10.
  - Đoạn ngoại lệ ADR-002: nơi 9 có trong danh sách, kèm ghi chú job retention; nơi 10 thành bắt buộc.
  - AC3 và ràng buộc: artifact của run thuộc tập nơi cho phép, phase 16 quét trace.
  - Mục redaction, hàng B6 trong bảng phase, "Hệ quả", "Câu hỏi mở": cập nhật cho khớp (Q1-Q11).
  - "Rủi ro": giả định 2 đã kiểm chứng. Thêm rủi ro job xoá artifact lỗi cả lô. Rủi ro "Credential lặp ở nhiều nơi lưu" cập nhật theo kết quả đo.
  - KHÔNG sửa ADR-002.
- `plan/20261125-2140-agent-loop-task-testing/phase-08-agent-task-trace.md`
  - Tiêu chí 3: thêm (a) bỏ `setup`, (b) action skipped, (c) `wait completed`, (d) từ chối `worker_result_mismatch` và op `failed|rejected|unknown`; thêm test riêng cho từng ca.
  - "Không làm": không bảng/migration, đã kiểm chứng ở phase 07 (mục 5 báo cáo spike). Mục rủi ro: cập nhật.
- `phase-13-review-boundary-adr002-guards.md`
  - Mục 4: BẮT BUỘC loại `playwright-output`, xét `worker-result`. Tiêu chí 5: test tương ứng.
  - Tiêu chí 6 (chữ ADR-002): liệt kê artifact của run (Q11) và ghi chú job retention. Thêm vào "Không làm": không đổi cấu hình artifact, không sửa job retention. Rủi ro: Q11 đã nằm trong phạm vi chấp thuận.
- `phase-16-end-to-end-fixture.md`: tiêu chí 4 thêm ca quét trace và screenshot thật bằng giá trị mẫu (kỳ vọng theo spike; có ở nơi lạ thì ESCALATE).
- `plan.md`: thêm dòng Q11 vào "Quyết định đã chốt" và bullet job retention vào "Lưu ý dễ vấp". Không đổi frontmatter, bảng "Phase", file phase 01-07.
- Phase 09-12, 14, 15: không sửa, vì leader/runner không nêu yêu cầu cụ thể.

## Xác nhận trích dẫn
- `application/artifact_retention.py:25-30` đã mở: vòng lặp bắt lỗi từng artifact và đếm `failed`, đúng như leader nói.
- `infrastructure/workflows/temporal_worker.py`: `artifact.retention.failed` ở `except` ngoài cùng của `expire_artifacts_forever`. Hàm nằm ở dòng 111-132 (leader và runner ghi 106-132, dòng 106-110 thuộc hàm khác), nên tài liệu trích 111-132.
- Các dòng còn lại (`docker-compose.yml:198-199`, số liệu DB, grep trace) lấy từ báo cáo runner/leader, đã được leader kiểm lại. Tôi không chạy lại.

## Việc ngoài phạm vi
Điều tra nguyên nhân `artifact.retention.failed`: user xử lý bằng `/h-fix`.
