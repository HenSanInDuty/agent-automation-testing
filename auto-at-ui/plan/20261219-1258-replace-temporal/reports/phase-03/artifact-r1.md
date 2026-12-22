STATUS: DONE

# Cập nhật progress.html cho phase 3

File: `plan/20261219-1258-replace-temporal/progress.html` (chỉ Edit, không viết lại cả trang, không nạp skill artifact-design, không publish).

Đã làm:
- Thay comment placeholder phase 3 bằng `<section id="phase-03" class="phase">`; không để lại placeholder cho phase 4 (phase 2 có để, nhưng prompt lần này không yêu cầu).
- `nav.toc`: thêm link "Phase 3".
- Bảng `#trang-thai`: phase 3 thành `completed`, row `phase-done`, tên có link `#phase-03`. Tile 2/7 thành 3/7, pending 5 thành 4. Tile "3 phase bắt buộc QA" giữ nguyên.
- Cân thẻ: 93 `<div` / 93 `</div>`, 12 `<table` / 12 `</table>`, `id="phase-03"` đúng 1.

Section phase 3 gồm: mục tiêu và người làm (kèm dòng phiên chính restamp manifest), ba ý bắt buộc (lỗi đã giải quyết, vì sao chọn cách này, thay đổi đang nằm trên máy: chưa commit, chưa rebuild stack, container cũ chạy build cũ tới phase 4), diff thật từng file, Database "không đụng", Test, Convention, Graph, Ponytail, Điểm lệch quy tắc, Kết luận (leader PASS, QA bỏ), Phase kế (phase 4).

## Cách tách số diff (git diff --numstat / status / --stat, `git show HEAD:... | wc -l` cho file xoá)
- Đọc trực tiếp, chỉ phase 3 sửa: `application/runs.py` +8/−17; `temporal_worker.py` +21/−37; 5 test (`test_outbox_publishing` +126/−62, `test_telemetry` +57/−11, `test_temporal_cancellation` +51/−62, `test_temporal_worker_concurrency` +71/−17, `test_checklist_analyzer` +10/−10); `checklist-upload.md` +206/−213; xoá `temporal.py` 170, `definitions.py` 50, `test_workflow_definitions.py` 57.
- Số SUY RA bằng phép trừ cộng dồn trừ phase trước (trang ghi rõ): `domain/ports.py` cộng dồn 18/4 trừ phase 1 (17/1) = +1/−3; `vision-exploration.md` cộng dồn 227/203 trừ phase 1 (225/201) = +2/−2; `README.md` cộng dồn 3/2 trừ phase 1 (1/1) và phase 2 (1/0) = +1/−1. Có thể lệch vài dòng so với diff phase 3 đứng riêng. Lưu ý: con số "vài trăm dòng" ở `vision-exploration.md` chủ yếu là của phase 1; phần phase 3 chỉ ~2/2. Con số 419/430 của leader là tổng cộng dồn hai file graph.
- `run-dispatch.md` untracked: 184 dòng (phase 2) nay 208 (net +24), không có +/− thật.
- Tổng bảng (không tính manifest và run-dispatch.md): +554/−712, net −158 (code sản phẩm −247, test +96, graph −7). Cộng run-dispatch.md net +24 thì −134.
- `manifest.json` +1/−1 là việc phiên chính, tách riêng trong callout (băm `domain/ports.py` `00c67372…` thành `2a55a1c0…`).

## Chỗ cần chú ý khi đọc
- Dòng STATUS developer ghi "118 test xanh", thân báo cáo ghi 117 passed + 1 failed; trang dùng số thân báo cáo và ghi chú sự khác biệt.
- Leader không chạy lại nhóm lớn (420 passed là số của developer); trang ghi đúng như vậy.
- Số liệu "7 run queued" và `UPDATE published_at` ở mục phase kế lấy từ trang phase 1 và prompt, không từ báo cáo phase 3.
- Không có comment `ponytail:` mới (theo báo cáo developer và leader).
- Điểm lệch quy tắc đã ghi: developer sửa chữ graph bằng script Python qua Bash thay vì Write/Edit, `hgraph check` exit 0 xác nhận; không có lệch nào khác được báo.
