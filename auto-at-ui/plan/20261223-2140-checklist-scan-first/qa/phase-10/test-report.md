# QA phase 10: test report

QA VERDICT: PASS (tiêu chí 11 chờ user, theo plan được phép)

Môi trường: stack local Docker (control-plane, job-worker, claude-bridge v7; dashboard; Postgres alembic `a3c5e7f9b1d2`), pytest trên host với Postgres 55437, Windows 11. Không chạm mongchiton.vn, không mở localhost:3000, không gọi Claude, không sửa code sản phẩm.

Đã chạy lại ở lượt này: docker ps, healthz, prompt version, cột page_map, dump, ruff, hgraph check (+ `--changed`), `tests/test_checklist_map.py` (42 passed), `tests/test_checklist_analysis_routes.py` (108 passed, 275,77 s). Output ở các file `.out` cùng thư mục.

Coverage: 8 kiểm stack, 2 test bản sửa crop, 11 tiêu chí; 10 tiêu chí có bằng chứng (dẫn phase trước + stack thật phase 10 + chạy lại), tiêu chí 11 chờ user.

Stress test: không cần, lượt này không đổi vòng lặp lớn, query, job hàng loạt hay transaction.

## Chưa phủ
- Tiêu chí 11 (đo trên 437f7a10 / mongchiton.vn): chờ user, cố ý.
- Lỗi outbox độc `evidence.py:54` (sự kiện `feaf97cb-...`, 485 artifact vượt trần 100): có từ trước, user quyết. Hiện còn: 1 sự kiện chưa xuất bản, job-worker ghi 57 `publish_failed` trong 1 phút. Hệ quả: mọi "Plan again" sau này có thể kẹt `analyzing` và gọi Claude lặp lại; phải xử lý trước khi đo tiêu chí 11.
- Ảnh cắt hiện trong dashboard thật (localhost:3000) sau bản sửa run_id: cấm. Bằng chứng gián tiếp: crop có `run_id` (R1/R2), harness vá cho 42/42 ảnh 200.
- Checklist đã lưu trước bản sửa vẫn thiếu `run_id` trong crop của `row.resolve`; cần "Plan again" (tốn Claude) hoặc duyệt lại. Chưa làm.
- Hồi quy tiêu chí 8 dùng checklist kế hoạch v1, không có checklist v6 thật.
- Người của project khác trong cùng tenant nhận 404: chưa kiểm (chỉ tenant khác).
- `--changed` exit 1 do dương tính giả đã biết (file tracked chưa commit); `hgraph check` toàn bộ exit 0.
- Một test cũ `phase10_qa::test_qa_dump_sources_for_the_worker_check` đỏ do thư mục `.pytest-artifacts/phase-10/sources` hỏng (Errno 22, môi trường Windows); không chạy ở lượt này.
- Tiến trình tôi mở: không; Postgres 55437 có sẵn để nguyên.
