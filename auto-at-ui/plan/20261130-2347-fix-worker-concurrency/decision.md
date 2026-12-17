# Quyết định phạm vi fix F-W1 (2026-11-30)

User (2026-11-30): "chạy tiếp giúp tôi, cứ chạy hết, không cần qua tôi duyệt" → phiên chính chốt phạm vi thay user, không dừng ở cổng Gate 2.

Làm:
- Gói 1 (worker, gốc chính): giới hạn đồng thời trong worker tại điểm mọi caller đi qua (`execute.ts` execute + preflight), kích thước bằng env (mặc định 2); thời gian chờ hàng đợi không tính vào trần 65 s và không làm request vượt timeout 90 s của control-plane (`infrastructure/runners.py:31-33`); tách timeout/spawn khỏi `policyResult` (`execute.ts:401`) thành lỗi hạ tầng, giữ `status: errored`. Phiên vision `session_open`: developer đo 2 run + 1 phiên rồi chọn cách nhỏ nhất không vượt `pids_limit`; được nâng `pids_limit`/`mem_limit` trong `docker-compose.yml` CHỈ khi số đo chứng minh cần, ghi số đo.
- Gói 2 (control-plane a): config `temporal_max_concurrent_runs` (mặc định 2) dùng chung cho `ThreadPoolExecutor` và `max_concurrent_activities` (`temporal_worker.py:211`).
- Gói 3 (control-plane c): dòng agent `unavailable`/`error` chạy lại được qua "chạy lại lô lỗi" (`checklist_execution.py:394-400`, khoá `checklist_agent_rows.py:81-83,183-184`).
Ghi nợ (không làm): gói 4 (resolve chạy lại khi lô hỏng do hạ tầng), gói 5 (mã riêng cho lỗi hạ tầng ở control-plane).
Sau fix: chạy phase 11 của plan checklist-upload. Dừng trước phase 12 (production, cần user đồng ý).
