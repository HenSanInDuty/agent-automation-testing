# Phase 6 (B3) — test report, phần chạm stack (QA r2)

QA VERDICT: PASS (11 pass, 1 không đo, 1 ghi nhận graph). Bổ sung cho `test-report.md` r1, không ghi đè.

## Môi trường
Stack local 2026-12-13 ~22:00 (UTC+7). `temporal-worker` build r2 (khởi động ~21:55:55, vòng đầu 21:56:07). Postgres `auto-at-ui-postgres-1`, RustFS bucket `auto-at-artifacts` (20 908 object). Chỉ đọc: SELECT, `docker logs`, Loki, `list/head/get` S3 qua `/app/.venv/bin/python` trong temporal-worker (script `s3ro-readonly-probe.py`, không in secret), API control-plane 7000 bằng header auth local, agent-browser tới dashboard 3000 (mock `/auth/me`). Đã `close --all` trình duyệt; không mở tiến trình nào khác.

## Kết quả chính
- Tiêu chí 9: `3703 − 88 − 100 = 3515`, SELECT hiện tại `3515`. Vòng r2: đúng một `artifact.retention.completed`, `deleted_count=100`, `failed_count=0`, `failed_by={}`, không `artifact.retention.failed` sau 21:50.
- Vòng r1 (21:51:07, trước bản sửa `file://`): `deleted=88 failed=12` (đúng 12 dòng `file://`), đã được r2 giải quyết: `file://` còn 0 dòng, run `3b6f99fa…` và `c37b05ec…` 0 dòng.
- 4 dòng `artifact.retention.failed` `AttributeError` (20:10, 20:12, 20:49, 21:49:44) đều từ build trước 21:50; không có dòng nào sau.
- Đã xoá: 3 run ngẫu nhiên (`aa64e181`, `e5367feb`, `07accd1d`) 0 dòng DB, 0 object dưới prefix, GET/HEAD key = `NoSuchKey/404` (12/12), đối chứng dương HEAD/GET 200 trên run còn sống. Không dòng DB nào thiếu object (0/9457).
- Chưa hạn: 3 artifact ngẫu nhiên tải qua API 200, size và sha256 khớp `checksum`. 3 run fixture phase 2 còn 9/11/11 dòng (hạn 2027-01-12).
- Run cũ mất bằng chứng: API 200 + `[]`; trang run hiện "No artifacts were retained for this run.", không alert lỗi.
- Log: worker không error; control-plane 28 dòng, 0 error/warning/5xx.

## Nguyên tắc chọn mẫu (S-03) và hạn chế
Vòng không log id artifact đã xoá, DB không có bản trước. Phương pháp suy: `job` xoá theo `order by retention_until, id` nên mọi dòng cũ hơn mốc `min(retention_until)` còn lại (2026-12-06 13:33:33Z) đã bị xoá. 39 run hiện 0 dòng `artifacts` mà `test_runs.result.artifacts` có liệt kê artifact (5 mỗi run, kind `playwright-output, origin-policy, playwright-2, runner-log, artifact-manifest`); lấy ngẫu nhiên 3 run trong đó (trừ 2 run `file://`). Đây là suy luận, không phải bằng chứng trực tiếp rằng từng id đã ở trong bảng trước đó. Key S3 suy ra từ tên nội dung băm (hai kind có hash cố định, đã kiểm trên run còn sống), nên GET dùng 2 key đoán trúng/không cho từng run; mạnh hơn là list prefix rỗng (0 object dưới run).
Số khớp độc lập: 12 dòng `file://` + 88 + 100 = 200 dòng đã xoá; mốc ngày 2026-12-06 13:33Z khớp run tạo đến 2026-11-29 13:32 (retain 7 ngày).

## Ghi nhận ngoài phạm vi
- 539 object mồ côi trong RustFS thuộc 49 run id không tồn tại trong `test_runs` (tenant `compose-dashboard-*`, 11 object/run; có sẵn từ trước). Job không dọn được vì đi từ bảng `artifacts`. Nếu muốn dọn: cần việc riêng.
- Còn 3515 dòng quá hạn: ~36 giờ nữa (100 dòng/giờ); sau khi xoá hết, trang run các run mới cũng chuyển sang "No artifacts were retained".
- `/runs/{id}/report` 404 trên run cũ là hành vi có sẵn.

## Không đo / chưa test được
- Vòng thứ ba: vòng kế dự kiến ~22:56, xa hơn 40 phút, KHÔNG ĐO. Mỗi vòng mới chỉ đối chiếu lại bằng cùng công thức (`3515 − deleted_count`).
- Kiểm tra từng id đã xoá: không có (xem hạn chế).
- Đăng nhập dashboard thật: dùng mock `/auth/me` như phase 5.
- Stress test: không cần — job 100 dòng/giờ đã có trần, không đổi truy vấn/lock; không có endpoint gọi dày.
- Benchmark vision (`benchmark/vision/accuracy/runs/**`) có đọc lại artifact từ RustFS không: không kiểm trong phase này.

## Graph
`hgraph check` exit 0 ("10 graph, 748 file source, Không có vấn đề"). `hgraph check --changed` exit 1: `uncovered-changed` 246 file do cây dơ chưa commit (false positive đã biết), gồm `artifact_retention.py`, `runners.py`, `temporal_worker.py`, `tests/test_artifact_retention.py`; không có `drift` hay `stale-file`. Đề xuất đã nêu ở r1/dev: `hgraph add` các file retention vào một graph (quyết định phiên chính).

## Tài liệu
`qa/phase-06/test-cases-stack.md`, `qa/phase-06/evidence-s3-get-deleted.txt`, `qa/phase-06/s3ro-readonly-probe.py`, ảnh `run-deleted-evidence.png`, `run-deleted-evidence-tab.png`.
