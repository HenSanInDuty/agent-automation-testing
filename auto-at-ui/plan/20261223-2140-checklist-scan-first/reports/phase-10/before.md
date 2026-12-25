# Phase 10 step 1: mốc trước khi nâng (stack v6)

Ghi lúc 2026-12-25 ~07:50 (giờ máy), stack đang chạy `checklist-analysis-v6` (đã kiểm: `PROMPT_VERSION = "checklist-analysis-v6"` trong container control-plane và job-worker; alembic head cũ `c7d9e1f3a5b8`, chưa có cột `page_map`).

## Checklist dùng làm mốc

- Mã: `ca7b43ce-e3e7-4f45-9625-4b76ba4268fa`, đích `http://task-target:7300/checklist`, trạng thái `done`, 15 dòng, cả 15 dòng là `check`, không có bản đồ trang (chưa có cột).
- `plan_hash` = `e26f2ec397b4db89fb4bdb409ee790c6eca693073ee380034f4286e0dcad3691` (bằng `resolved_plan_hash`).
- Lệch với lời dặn của phase, nêu rõ: không có checklist local nào lập kế hoạch bằng v6 trên `/checklist`. Mọi checklist local trỏ fixture có kế hoạch từ `checklist-analysis-v1` (lưu trong `checklist_analyses`), và dòng đã được người sửa (`plan_source: human`). Tôi không gọi Claude để lập mới (giữ ba lần cho bước 5). Với tiêu chí 8, điều cần kiểm là checklist KHÔNG có bản đồ: cùng `plan_hash`, không tự đổi trạng thái, tìm lại / chạy lại cho cùng kết quả từng dòng. Điều đó không phụ thuộc phiên bản prompt đã lập kế hoạch.

## Điều kiện đã xác nhận

- Worker với tới fixture bằng `http://task-target:7300` (service `task-target` trong `docker-compose.agent-loop.yml`): từ container `playwright-worker` `fetch('http://task-target:7300/scan')` trả 200; từ `control-plane` cũng 200.
- Địa chỉ nằm trong danh sách site được phép của project: lần chạy lại dưới đây không bị `target_origin_not_allowed` (POST resolve 202, POST runs 202).
- Fixture có các trang `/scan` của phase 01 (200). Không phải build lại image fixture.

## Cách ghi

`.pytest-artifacts/p10/p10.py` (header auth local). Hai file kèm: `before-stored.json` (đọc trạng thái đã lưu từ lần chạy cũ) và `before-rerun.json` (sau một lần `POST /resolve` rồi `POST /runs` với `Idempotency-Key` mới trên stack v6: 10 run mới, `runs_done 10/10`, trạng thái `done`).

`before-stored.json` và `before-rerun.json` giống nhau từng dòng (`rows` bằng nhau): lần chạy lại cho cùng kết quả.

## Tìm phần tử (số khớp mỗi khung) và kết quả chạy từng dòng

| dòng | kind | tìm (mobile / desktop) | chạy (desktop / mobile) |
|---|---|---|---|
| 2 | viewport_visible | 1 / 1 | pass / pass |
| 3 | cursor_on_hover | - / 1 | pass / na |
| 4 | text_present | 1 / 1 | pass / pass |
| 5 | text_present | 1 / 1 | pass / pass |
| 6 | style_on_hover | - / 1 | pass / na |
| 7 | attribute_literal | 1 / 1 | pass / pass |
| 8 | attribute_literal | 1 / 1 | pass / pass |
| 9 | link_target_blank | 1 / 1 | pass / pass |
| 10 | link_target_blank | 1 / 1 | pass / pass |
| 11 | text_present | 1 / 1 | pass / pass |
| 12 | viewport_visible | 2 / 2 | error / error |
| 13 | viewport_visible | 0 / 0 | error / error |
| 14 | seo_meta | 1 / 1 | pass / pass |
| 15 | seo_meta | 1 / 1 | pass / pass |
| 16 | url_slug | 1 / 1 | pass / pass |

Tổng: pass 24, error 4, na 2 (dòng 12 là tìm thấy 2 phần tử, dòng 13 là 0: hai ca lỗi có chủ ý của fixture).
