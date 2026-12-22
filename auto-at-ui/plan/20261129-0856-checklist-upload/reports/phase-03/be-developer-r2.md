STATUS: DONE (bước đo 6 và phép thử publish đã chạy trên stack; không sửa code)

# Phase 3 — bước đo và phép thử publish (be-developer, vòng 2)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` đã đọc ở r1; lượt này không viết code.
- graphs: không đổi file nào, không cần graph mới. `docs/graphs/codex-bridge.md` đã cập nhật ở r1.
- blast radius: 0 file sửa trong repo (chỉ sửa văn bản báo cáo r1 theo yêu cầu).

## Thiết lập
Stack đã build lại bởi phiên chính (control-plane, temporal-worker, claude-bridge; Alembic `d1f3a5c7e9b2`). Producer giữ `CODEX_BRIDGE_ENGINE=codex`; điều kiện `bridge_engine_not_claude` đã bị gỡ (be-developer-junior-r1). Không đổi env, không `docker compose`, không migration. Project đo: "Task UI e2e" (`3f2d6c6e-...`), origin cho phép `http://task-target-e2e:7300` (lần đầu dùng `task-target:7300` bị `target_origin_not_allowed`, đổi `--target-url`). Header local `demo-tenant` / `tenant_admin`.

## Bước đo (workbook tổng hợp 35 dòng)
- Lần 1 (14:47:36): `analysis_state=failed`, `failure_reason=bridge_model_unavailable`, 6,3 giây, 0 token → token Claude bị thu hồi. Chạy `uv run python scripts/export_claude_bridge_token.py C:/Users/hen/.auto-at/claude-bridge-secrets` một lần: `wrote claude-oauth-token; access token expires in 7.5 h`.
- Lần 2 (14:47:51): thành công. Kết quả (`reports/phase-03/measure-r2.json`, không có chữ của dòng):

| Chỉ số | Giá trị |
| --- | --- |
| Thời gian một lô 35 dòng (từ POST tới `completed`) | 16,5 giây |
| Số lần thử | 1 |
| Token vào / ra | 5 296 / 1 829 |
| Trạng thái | analysis `completed`, checklist `analyzed`, `failure_reason` null |
| Phân bố lớp | check 7 (20%), agent 8 (23%), manual 20 (57%) |
| `check_kind` | link_target_blank 2, style_on_hover 1, cursor_on_hover 1, viewport_visible 1, text_present 1, url_slug 1 |
| Lý do manual | other 7, design_comparison 5, low_confidence 4, needs_account 2, target_missing 2 |
| `skewed` | false (manual 57% dưới 80%; check 20% dưới 90%) |

Nhận xét: không có `carousel_autoplay`/`network_state`/`attribute_literal`/`seo_meta` dù mẫu có ca tương ứng (slide, API rỗng/lỗi, title/description); 2 dòng `target_missing` và 4 `low_confidence` cho thấy model hay bỏ mô tả phần tử hoặc tự thấy thiếu chắc chắn. Chưa phải lỗi (phân bố không lệch); đáng xem lại prompt khi phase 5 có oracle thật. Số lô 35 dòng mất ~16 giây, thấp hơn nhiều so với trần 120 giây; sáu lô liên tiếp ước ~1,7 phút, không phải 12 phút.

## Phép thử "run thường vẫn được publish khi có event phân tích trong hàng"
Script `scratchpad/p3-measure/publish_check.py` (đầu ra `reports/phase-03/publish-check-r2.json`). Mốc thời gian tính từ lúc gửi yêu cầu phân tích (giây), kèm UTC từ DB/log:

| Giây | UTC | Sự kiện |
| --- | --- | --- |
| 0,3 | ~07:48:25 | `POST /analysis` → 202, một event phân tích vào hàng |
| 1,4 | ~07:48:26 | `POST /runs` (test case sẵn có của project) → 201, `queued` |
| 1,5 | — | analysis `running` (bộ publisher đang giữ lô, gọi Claude) |
| ~17-21 | 07:48:42,3 | event phân tích được đánh dấu published (lô xong); analysis `completed` ở giây 21,3 theo poll |
| — | 07:48:43,4 | `test.run.requested.v1` được publish (`outbox_events.published_at` 07:48:43,383); log worker `run.dispatch.started ... queue_delay_ms=3495` |

Kết luận: run thường được publish ngay lượt kế sau khi lô đang chạy xong (~1 giây), không đợi thêm lô nào; thời gian chờ của run ≈ phần còn lại của lô đang giữ vòng publish (ở đây ~17 giây, đúng dự đoán "chờ tối đa một lô"). Tiêu chí đạt.
Ghi chú ngoài phạm vi: run đó vẫn `queued` vì worker Playwright từ chối request (`runner.request.validation_failed`, test case cũ `generated-6a0c3309...` của phiên agent trước đây); đây là lỗi của test case được chọn, không liên quan tới publish/phân tích. Run này (id `135d4f86-f23f-41e2-b703-87026ee19bf4`) và hai checklist đo (`495f6456-...`, một checklist thứ hai của phép thử publish) còn lại trong DB stack local, có thể dọn tay.

## Thay đổi so với r1
- Mục stack của r1 ghi phải đặt `CODEX_BRIDGE_ENGINE=claude`: đã sửa trong r1 (quyết định mới: không đổi env producer).
- Ba điểm "Cần quyết định" còn lại của r1: điểm trần chi phí và điểm rollback giao dịch vẫn mở; số đo trên cho thấy một lô 35 dòng ≈ 7,1k token.

## Sau bước đo
Không sửa code, nên không cần build lại image. Không có `NEEDS_PERMISSION`. Không còn tiến trình/container do tôi mở (`p3-pg` đã xoá ở r1; lượt này chỉ gọi API và `docker exec ... psql` chỉ đọc).
