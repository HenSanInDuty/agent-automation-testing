# Sửa các FAIL của QA phase 11 (2026-12-01)

Nguồn: `plan/20261129-0856-checklist-upload/reports/phase-11/qa-r1.md` (F-1..F-4).
User (2026-11-30): "cứ chạy hết, không cần qua tôi duyệt" → phiên chính chốt phạm vi; phase 11 không được sửa code sản phẩm nên F-1, F-2 sửa ở fix riêng này (chủ sở hữu phase 5/6).

- F-1 (phase 6, `application/checklist_execution.py:289-291,374-375`): duyệt lại cùng `plan_hash` sau sửa-rồi-hoàn-tác phải đưa checklist về `approved` (hoặc `POST /runs` chấp nhận quyết định duyệt khớp hash hiện tại) — không còn ngõ cụt 409 `plan_changed`. Giữ: duyệt bất biến, người duyệt khác người tạo, plan_hash phải khớp.
- F-2 (phase 5/6, hạn 600 s): mục tiêu đo được — checklist 196 dòng trên fixture cục bộ với 2 run đồng thời: resolve và chấm điểm xong với 0 ô `run_timeout`/`resolve_missing` do hết hạn; khi một checklist chốt quá hạn, các run còn `queued` của nó bị huỷ (không gửi thêm request tới site đích). Developer chọn tổ hợp nhỏ nhất trong: hạn tính theo khối lượng/hàng đợi thay vì cố định từ lúc tạo; huỷ run quá hạn; tăng số test mỗi run (mặc định plan: 6, mỗi lô xấu nhất < 60 s). Ghi số đo.
- F-3 (`plan/.../reports/survey/input/dump_xlsx.py`, file của plan): sửa 10 lỗi ruff, không đổi hành vi.
- F-4: `hgraph add` 71 file thật chưa thuộc graph theo lệnh trong qa-r1.md (spec mẫu, `runs.py`, `temporal.py`, `test_run_use_cases.py` → `checklist-upload`; `contract.spec.ts` → `playwright-vision-worker`; `app-shell*` → graph dashboard phù hợp).
Sau sửa: QA phase 11 vòng 2 chỉ kiểm F-1..F-4 + hồi quy liên quan. Dừng trước phase 12 (production).
