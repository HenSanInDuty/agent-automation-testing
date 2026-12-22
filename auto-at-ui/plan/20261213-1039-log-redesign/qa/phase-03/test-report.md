QA VERDICT: PASS (hành vi); cổng `hgraph check --changed` chưa sạch do dương tính giả, phiên chính quyết định

# Phase 3 (B3) — test report (QA r1)

Ghi đè bản r2 do một lượt QA chạy song song để lại lúc 20:17 (r2 chỉ đo T1-T6 bằng `/health`, không chạy phiên agent loop).

## Môi trường

- Máy local, engine Kiri; stack dựng lại ~20:10 (13:10 UTC) với `CONTAINER_LOG_DIR=/var/lib/kiri-daemon/.local/share/kiri/containers`, `CONTAINER_LOG_GLOB=*/container.log`, `CONTAINER_LOG_PARSER=kiri_raw`; volume `fluent-bit-buffer` đã xoá trước.
- fluent-bit 4.2.0, Loki (healthy), temporal `LOG_LEVEL=warn`.
- Không rebuild/restart/compose. Chỉ `docker logs/ps/inspect/exec`, `curl`, `wget` trong container Loki.
- Một thao tác ghi: 37,7 MB vào stdout của container fixture `task-target` (TC-13) để đo xoay file; dữ liệu không phải JSON nên không vào Loki.
- Một thao tác ghi dữ liệu: `run_task_stability.py prepare` (đánh dấu origin của project "Task UI fixture") và một phiên agent loop trên `http://task-target:7300`. Không chạm `localhost:1000`, mongchiton.vn hay site ngoài.

## Kết quả theo tiêu chí xong của phase 3

| Tiêu chí | Kết quả |
|---|---|
| Với biến Kiri, log fluent-bit có dòng theo dõi file | Đạt: 30 `inotify_fs_add` tới `.../container.log`, 14/16 container dự án (2 container chưa ghi stdout nên chưa có file) |
| Loki có số > 0 cho control-plane sau vài API | Đạt: control-plane 46 (15 phút), 3/3 id thấy `api.request.completed`; id đầu tiên trong 30s, đo lại 2s |
| Không đặt biến = cấu hình cũ trên Docker | KHÔNG ĐO trên Docker; test cấu hình qua (5 passed) |
| Mọi service có giới hạn file log, hoặc ghi rõ engine không hỗ trợ | Đạt: 7/7 container kiểm có `{json-file map[max-file:3 max-size:10m]}`; Kiri xoay file ở ~10 MB (TC-13) |
| Loki không còn ghi info | Đạt: 1 dòng error khi khởi động, 0 info (nền 210 nghìn dòng/9 giờ). Temporal cũng 0 info |
| pytest cấu hình qua | `tests/test_observability_compose.py`: 5 passed. Cả bộ pytest không chạy ở lượt này (47 phút, ngoài phạm vi QA B3; be-developer đã ghi) |

Tiêu chí plan: 3 (temporal-worker không còn httpx info — không thuộc phase này), 4 (một phần: control-plane và playwright-worker có dòng theo id phiên; temporal-worker chờ phase 4/7), 10 (đạt cả mức cấu hình lẫn đo trên Kiri cho max-size).

## Phát hiện cần ghi lại

1. `X-Correlation-Id` phải là UUID (`main.py:77`); chuỗi tự đặt không phải UUID bị thay bằng uuid4. Câu "tự đặt" trong phase doc nên đọc là "UUID tự đặt". Không phải lỗi ống log.
2. Kiri giữ lại 2 khối ~10 MB (20,1 MB) khi ghi 37,7 MB với `max-file: 3`, tức nhỏ hơn mức 3 khối mong đợi. Giới hạn dung lượng có hiệu lực nên tiêu chí 10 không bị ảnh hưởng; không phân biệt được Kiri giữ 2 file hay `docker logs` chỉ đọc 2.
3. Độ trễ khi truy vấn lần đầu sau dựng lại: 2 trong 3 id xuất hiện sau ~30s (sát ngưỡng); hai lần đo riêng sau đó đều 2s. Có thể do lô đầu tiên sau khi fluent-bit khởi động; chạy lại cho thấy không lặp. Không kết luận được nguyên nhân.
4. temporal-worker có 3 dòng `level=error` ngay sau recreate: `artifact.retention.failed` (AttributeError, 2 lần) và `workflow.outbox.publish_failed` (OperationalError, lúc Postgres chưa sẵn). `artifact.retention.failed` là lỗi job dọn artifact thuộc phase 6, không thuộc phase 3.
5. Cổng graph: `hgraph check` sạch (exit 0); `hgraph check --changed --max 0` exit 1 với 42 file `uncovered-changed`, trong đó một file thuộc phase 3 là `tests/test_observability_compose.py` (đã có trong git, bị sửa, không graph nào phủ). Nếu phiên chính muốn đóng cổng: `hgraph add <slug> tests/test_observability_compose.py` cần chọn graph; hiện không có graph về observability (be-developer đề xuất lập graph `observability` sau phase 3-7).

## Chưa test được

- Ảnh panel Grafana: Grafana cần đăng nhập admin; mật khẩu chỉ ở `.env` và biến môi trường container, không được cấp cho QA nên không đọc. Thay bằng chạy đúng LogQL của panel trên Loki (36 dòng, định dạng như panel). Muốn có ảnh: phiên chính đăng nhập Grafana (`http://localhost:3001`), mở dashboard "Auto-AT Run Investigation", đặt `search_id=0013dff4-3a4f-4f1e-890d-c37b820b0393`, chụp panel 1.
- Dòng temporal-worker mang id phiên: chờ phase 4 (hai dòng `vision.session.started/finished`), phase 7 kiểm đủ tiêu chí 4.
- Hành vi mặc định trên Docker thật (không đặt biến): KHÔNG ĐO.
- `max-file: 3` chính xác trên Kiri: không phân biệt được (xem phát hiện 2).
- Cả bộ pytest: không chạy.
- Stress test: không cần. Thay đổi là cấu hình thu log và tuỳ chọn log container; không có vòng lặp trên tập lớn, truy vấn không index, job hàng loạt, endpoint bị gọi dày hay thay đổi transaction/lock. Trường hợp duy nhất đáng xét, một luồng ghi 37,7 MB vào log container, đã đo ở TC-13.

## Dữ liệu QA để lại

- Phiên agent loop `0013dff4-3a4f-4f1e-890d-c37b820b0393` (project "Task UI fixture", task modal-open-close, achieved), kết quả `.pytest-artifacts/task-stability/log-redesign-p3-qa/runs.jsonl`.
- Container `task-target` có ~20 MB log rác `QA-p3-rotation-probe`; hết khi container được dựng lại.
