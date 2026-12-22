STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` = "Không có vấn đề", exit 0. `hgraph check --changed --max 0` = exit 1, 42 `uncovered-changed`; 1 file là của phase 3 (`tests/test_observability_compose.py`, đã tracked, chỉ bị sửa, không graph nào phủ); 41 file còn lại thuộc phase khác. Dương tính giả đã biết (cây có thay đổi chưa commit), như QA phase 2. Theo luật cổng nghiêm thì chưa sạch: phiên chính quyết định (hướng dẫn trong `qa/phase-03/test-report.md`, phát hiện 5).
Đã test: 18 case — pass 13 / fail 0 / ghi nhận 1 (graph) / KHÔNG ĐO 4 (TC-07, TC-08 giao diện, TC-15, một phần TC-13 max-file)

## Kết quả chính

- fluent-bit theo dõi `container.log` của Kiri: 30 `inotify_fs_add`; 14/16 container dự án (2 container chưa ghi stdout nên chưa có file).
- Loki nhận log: control-plane, playwright-worker, temporal-worker, codex-bridge. 3/3 request có `X-Correlation-Id` (UUID) thấy `api.request.completed`; lần đầu trong 30s, hai lần đo độ trễ riêng sau đó đều 2s.
- Phiên agent loop thật trên fixture task-ui (`modal-open-close`, bridge claude online + authenticated, không cần sửa token): `0013dff4-3a4f-4f1e-890d-c37b820b0393`, achieved, 40,6s. `{service=~"auto-at-.+"} |= "<id>"` ra 36 dòng: 9 control-plane (trường `path`), 27 playwright-worker (trường `session_id`). `count_over_time({service="auto-at-temporal-worker"}[15m])` = 24 (> 0).
- Âm: chỉ có 4 giá trị label `service`; truy vấn loại `auto-at-.+` rỗng (log makemoney, lore-admin, buildx không vào Loki). Literal `{service!~"auto-at-.+"}` bị Loki từ chối 400 (cần matcher dương), dùng dạng `{service=~".+", service!~"auto-at-.+"}`.
- Loki `docker logs`: 1 dòng error lúc khởi động, 0 info (nền 210 nghìn/9 giờ). Temporal: `LOG_LEVEL=warn`, 0 info.
- `LogConfig` trên 7 container vừa dựng lại: `{json-file map[max-file:3 max-size:10m]}`.
- Kiri có áp giới hạn kích thước: ghi 37,7 MB vào stdout `task-target`, `docker logs` chỉ còn 20,1 MB (hai khối ~10 MB). Tiêu chí 10 đạt cả mức cấu hình lẫn đo; `max-file` giữ 2 chứ không phải 3 (xem test-report).
- Tác dụng phụ recreate: 16/16 container Up, dashboard 200, healthz 200, Grafana health 200; DB 33 projects, 1513 test_runs, 656 phiên vision (khảo sát sáng nay 648; +8 từ QA phase 1-2 và lượt này), 3 run QA phase 2 đọc được.
- `uv run pytest tests/test_observability_compose.py`: `5 passed in 0.20s`.
- Không có dòng lỗi/400 `reject_old_samples` nào trong log fluent-bit sau khởi động.

## FAIL

Không có.

## Chưa test được

- Ảnh panel Grafana "Session / correlation / trace / run search": KHÔNG ĐO. Grafana đòi đăng nhập admin, mật khẩu chỉ nằm trong `.env` / biến môi trường container và không được cấp cho QA; không đọc secret. Thay thế: chạy nguyên LogQL của panel (trích từ `observability/grafana/dashboards/run-investigation.json`, `$search_id` = id phiên) trên Loki, ra 36 dòng đúng định dạng panel (`OPERATION completed | stage=operation_execute | reason=observed | elapsed=1108ms | operation=...`). Để chụp ảnh: đăng nhập `http://localhost:3001`, dashboard "Auto-AT Run Investigation", `search_id=0013dff4-3a4f-4f1e-890d-c37b820b0393`.
- Dòng temporal-worker mang id phiên: chỉ có sau phase 4 (phase 7 kiểm tiêu chí 4 đầy đủ).
- Hành vi mặc định Docker (không đặt biến): KHÔNG ĐO trên Docker; chỉ test cấu hình.
- Cả bộ pytest: không chạy (47 phút, ngoài phạm vi QA B3).
- Stress test: không cần, đây là cấu hình thu log; trường hợp ghi lớn đã đo ở TC-13.

## Phát hiện phụ (không chặn phase 3)

1. `X-Correlation-Id` phải là UUID (`apps/control-plane/main.py:77`), chuỗi khác bị bỏ và thay bằng uuid4. Lần thử đầu của QA dùng chuỗi `qa-p3-...` nên không thấy; đã làm lại bằng UUID. Phase doc nên viết "UUID tự đặt".
2. Độ trễ log lần đầu sau recreate sát 30s cho hai trong ba id; đo lại 2s. Không lặp lại.
3. temporal-worker có 3 dòng `error` sau recreate: `artifact.retention.failed` (AttributeError, 2 lần; thuộc phase 6) và `workflow.outbox.publish_failed` (OperationalError, Postgres chưa sẵn lúc khởi động).
4. Lượt QA r2 chạy song song lúc 20:17 (`qa-r2.md`, kết quả T1-T6 khớp với lượt này) đã để `test-cases.md` và `test-report.md` ở thư mục QA; bản r1 này ghi đè hai file đó.

## Dữ liệu và tiến trình QA để lại

- Phiên `0013dff4-3a4f-4f1e-890d-c37b820b0393` trong database local; kết quả ở `.pytest-artifacts/task-stability/log-redesign-p3-qa/runs.jsonl`. `prepare` đã đánh dấu origin `task-target` trên project "Task UI fixture".
- `task-target` còn ~20 MB log `QA-p3-rotation-probe` trong `docker logs` (hết khi dựng lại container).
- Không tiến trình nào của QA còn chạy; không mở container, server hay stack.

## Tài liệu

- `d:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\plan\20261213-1039-log-redesign\qa\phase-03\test-cases.md`
- `d:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\plan\20261213-1039-log-redesign\qa\phase-03\test-report.md`
- Bằng chứng thô cùng thư mục: `evidence-fluentbit-inotify.txt`, `evidence-correlation-ids.txt`, `evidence-sid-query.txt`, `evidence-loki-docker-logs.txt`, `evidence-hgraph-check.txt`, `evidence-hgraph-check-changed.txt`
- Không có file automation mới: phase 3 là cấu hình; test sẵn có `tests/test_observability_compose.py` (5 passed) là tầng phù hợp.
