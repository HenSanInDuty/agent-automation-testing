STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` exit 0 ("10 graph, 748 file source, Không có vấn đề"). `hgraph check --changed` exit 1: uncovered-changed 246 file (cây dơ chưa commit, false positive đã biết; gồm artifact_retention.py, runners.py, temporal_worker.py, tests/test_artifact_retention.py); không drift/stale-file.
Đã test: 13 mục phần chạm stack — pass 11 / fail 0 / không đo 1 (vòng thứ ba) / ghi nhận graph 1

Bằng chứng chính:
- Vòng r2 (21:56:07): đúng 1 `artifact.retention.completed`, `deleted_count=100`, `failed_count=0`, `failed_by={}`; không `artifact.retention.failed` sau 21:50 (4 dòng `AttributeError` đều trước 21:50). Vòng r1 (21:51:07, build trước sửa `file://`): 88 xoá / 12 lỗi `ValueError/file`.
- Tiêu chí 9: 3703 − 88 − 100 = 3515; `count(*) where retention_until<=now()` = 3515.
- 3 run ngẫu nhiên đã mất bằng chứng (`aa64e181`, `e5367feb`, `07accd1d`): 0 dòng, 0 object dưới prefix, GET/HEAD `NoSuchKey/404` 12/12, đối chứng dương 200 trên run còn sống. DB→S3 thiếu 0/9457.
- 3 artifact chưa hạn tải qua API 200, size + sha256 khớp. 3 run fixture phase 2 còn 9/11/11 dòng (hạn 2027-01-12).
- `file://` còn 0 dòng; run `3b6f99fa…`, `c37b05ec…` 0 dòng.
- API run + artifacts: 200 và `[]`; trang run (mock `/auth/me`) hiện "No artifacts were retained for this run.", không lỗi. Log worker 0 error; control-plane 28 dòng 0 error/5xx.

Chưa test được / hạn chế:
- Vòng thứ ba: KHÔNG ĐO (vòng kế ~22:56, xa hơn 40 phút).
- Id artifact đã xoá không còn nguồn: mẫu "đã xoá" suy theo run (39 run có `result.artifacts` nhưng 0 dòng bảng), không chứng minh từng id đã ở trong bảng trước đó; key S3 đoán theo tên băm theo nội dung (đã đối chứng dương).
- Đăng nhập dashboard thật: dùng mock `/auth/me` như phase 5.
- Ngoài phạm vi: 539 object mồ côi trong RustFS thuộc 49 run không có trong `test_runs` (tenant `compose-dashboard-*`), có sẵn từ trước; job không dọn được.
- Stress test: không cần — trần 100 dòng/giờ sẵn có, không đổi truy vấn/lock.
Tài liệu: plan/20261213-1039-log-redesign/qa/phase-06/test-cases-stack.md, test-report-stack.md, evidence-s3-get-deleted.txt, s3ro-readonly-probe.py, run-deleted-evidence*.png
Dọn dẹp: agent-browser đã đóng; không tiến trình nào do QA mở còn chạy; không ghi DB/RustFS.
