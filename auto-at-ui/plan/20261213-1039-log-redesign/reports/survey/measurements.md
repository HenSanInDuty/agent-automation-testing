# Số đo hiện trạng (phiên chính đo ngày 2026-12-13, stack local đang chạy ~9 giờ)

Chỉ đọc: `docker logs | wc`, `docker system df -v`, `psql` SELECT. Không ghi gì vào stack.

## 1. Log stdout theo container (từ lúc container khởi động, ~8–9 giờ)

| Container | Dòng | Byte | Ghi chú |
|---|---|---|---|
| loki | 210 237 | 25.8 MB | log nội bộ mức info của chính Loki (`recalculate owned streams job`…), bị fluent-bit hút ngược lại vào Loki |
| temporal | 25 257 | 9.4 MB | log của Temporal server |
| control-plane | 8 820 | 2.5 MB | xem bảng 2 |
| grafana | 4 895 | 0.64 MB | |
| postgres | 934 | 0.13 MB | |
| temporal-worker | 726 | 0.23 MB | xem bảng 2 |
| fluent-bit | 626 | 0.04 MB | |
| playwright-worker | 224 | 0.10 MB | xem bảng 2 |
| claude-bridge | 69 | 0.03 MB | |
| dashboard | 10 | 212 B | |

`observability/fluent-bit/fluent-bit.conf` tail `/var/lib/docker/containers/*/*-json.log` với `Read_from_Head On`:
hút log của **mọi** container trên máy, kể cả container không thuộc dự án này (makemoney, lore-admin, buildkit).

## 2. Log first-party đếm theo `event`

control-plane (8 820 dòng):
- `uvicorn.access` 4 296 + `api.request.completed` 4 296 → mỗi request ghi **hai** dòng; hai loại này chiếm 97% log
- `httpx` 244 (log INFO của thư viện httpx cho từng request đi ra)
- `uvicorn.error` 4

temporal-worker (726 dòng):
- `httpx` 590 (81%)
- `workflow.outbox.published` 76, `temporalio.workflow` 23, `application.reporting_events` 23,
  `artifact.retention.failed` 9, `vision.worker.rejected` 5

playwright-worker (224 dòng):
- `vision.request_completed` 87, `vision.request_rejected` 85, `vision.dom.page_text` 9,
  `vision.dom.coverage_limited` 9, `runner.*` ~28

## 3. Postgres (volume 177 MB)

| Bảng | Kích thước | Số dòng (ước lượng) |
|---|---|---|
| activity_events | 33 MB | 31 316 |
| visual_operations | 12 MB | 5 376 |
| visual_exploration_states | 8.7 MB | 2 564 |
| visual_operation_frames | 7.0 MB | 8 800 |
| test_runs | 6.6 MB | 1 383 |
| outbox_events | 4.6 MB | 2 150 |
| artifacts | 3.8 MB | 8 197 |
| audit_events | 3.0 MB | 9 937 |

`activity_events` (cột: id, tenant_id, run_id, correlation_id, source, stage, status, safe_summary, metadata jsonb,
occurred_at, visual_exploration_session_id, progress_key) — dữ liệu từ 2026-08-03 tới nay, không thấy xoá.

Theo `source | stage | status | số dòng`:
- vision | origin.observed | info | 6 510
- vision | operation.prepared | info | 5 364
- vision | operation.executing | info | 5 364
- vision | operation.completed | info | 5 327
- vision | edge.proposed | running | 2 372
- vision | locator.verified | info | 1 752
- vision | codex.queued / codex.started / codex.validating / codex.completed | running | ~1 700 mỗi loại
- workflow | dispatch | running | 1 493 ; workflow | completed | passed 1 187 / failed 264
- vision | agent.step | running | 1 148
- vision | state.restore_started 1 032 / state.restored 999
- vision | candidate.requested 753 / candidate.received 712
- còn lại < 700 mỗi loại

Mỗi phiên vision (648 phiên): min 4, trung bình 63, max 971 dòng activity_events.
Mỗi run thường (1 500 run): trung bình 2, max 11.

`audit_events` (9 937): `vision.operation_frame_read` 6 039 (61% — ghi audit cho mỗi lần **đọc** một frame),
`run.created` 1 505, `vision.exploration_requested` 655, `vision.exploration_completed` 470, còn lại < 200.

## 4. Kho artifact (volume `rustfs-data` 9.17 GB, `execution-artifacts` 50 MB)

Bảng `artifacts` chỉ giải thích ~0.8 GB:
- `playwright-4` 183 file, 671 MB (trung bình 3.7 MB/file)
- `playwright-3` 439 file, 59 MB ; `playwright-5` 180 file, 38 MB
- `*-trace` / `*-video` của benchmark: vài MB mỗi loại
- `artifact-manifest` 1 492 file, `playwright-output` 1 433, `runner-log` 1 492 (mỗi file < 1.2 KB)

Phần còn lại của 9.17 GB (~8.4 GB) không nằm trong bảng `artifacts` — cần khảo sát xem là frame vision, ảnh chụp, hay thứ khác.

## 4b. Request tới control-plane theo path (đo thêm sau khảo sát FE, từ `uvicorn.access`)

4 322 request trong ~8.5 giờ:
- `GET /healthz` 2 946 (68%) — healthcheck của Docker mỗi 10 giây; mỗi lần sinh 2 dòng log → 5 892 / 8 820 dòng (67% log của control-plane)
- `GET /vision/explorations/:id` 542 ; `.../screen/stream` 345 ; `GET /runs/:id` 107
- `GET /vision/providers` chỉ 37 → giả thuyết "polling `/vision/providers` 5 giây là nguồn chính" của khảo sát FE **không đúng với mẫu này** (polling đó có trong code nhưng chỉ chạy khi tab Vision mở với provider bridge)
- còn lại < 45 mỗi path
- Giờ không ai thao tác: đều ~357 request/giờ = healthcheck

Dòng `api.request.completed` chỉ có `correlation_id`, `trace_id`, `span_id`, `status_code` — **không có method, path, thời lượng**.
Muốn biết request nào thì phải đọc dòng `uvicorn.access` đi kèm (có method + path, không có thời lượng, không có correlation_id).

temporal-worker, dòng `httpx` (590): toàn bộ là gọi `playwright-worker:7100` — frame 132, origins 100,
prepare 68, ack 68, observations/dom 68, execute 66, tạo/xoá phiên 32+32. Mỗi dòng chỉ có URL + mã trạng thái, không thời lượng.

## 4c. Đo thêm theo "Cần đo thêm" của khảo sát BE

- **Loki không nhận log**: `count_over_time({service=~".+"}[10h])` trả rỗng; lấy mẫu theo ngày cho 4 ngày gần nhất đều rỗng.
  Dòng cuối cùng trong Loki có timestamp 2026-11-22. Tổng 30 ngày: control-plane 44 622, playwright-worker 10 441,
  temporal-worker 9 635, codex-bridge 136 (đều từ trước 22/11).
  Nguyên nhân: engine là Kiri (`docker info`: Name kiri, Root Dir `/var/lib/kiri`), file log container nằm ở
  `/var/lib/kiri-daemon/.local/share/kiri/containers/<id>/container.log`, còn fluent-bit mount và tail
  `/var/lib/docker/containers/*/*-json.log`. Log fluent-bit không có dòng `inotify_fs_add` nào (không theo dõi file nào).
  → Câu "Loki tự hút log của chính nó" ở mục 1 là SAI: `redact.lua` loại mọi record không phải first-party, và hiện tại không có gì tới Loki cả.
- **Frame vision**: `visual_operation_frames` 10 825 frame, tổng `byte_count` 7 633 MB, trung bình 722 KB/frame, 16 frame đã xoá,
  từ 2026-10-12 tới nay → giải thích phần lớn 9.17 GB của RustFS.
- **Retention artifact hỏng**: `artifact.retention.failed` mỗi giờ một lần (dòng log chỉ có message, không có loại lỗi).
  3 703 / 9 570 dòng `artifacts` đã quá `retention_until` mà chưa xoá; cái cũ nhất hết hạn 2026-08-22.
- **`playwright-N`**: `playwright-4` = `trace.zip` (181 file, TB 3.8 MB), `playwright-5` = `.webm` video (180, TB 215 KB),
  `playwright-3` = `.png` (417, TB 144 KB), `playwright-2` = `.json` 57 byte.
- **Index** (`pg_stat_user_indexes`, từ lần reset thống kê gần nhất): `activity_events` dữ liệu 14 MB, index 19 MB.
  `ix_activity_events_correlation_timeline` 0 lượt quét (4.1 MB), `ix_activity_events_run_timeline` 1, `..._vision_session_timeline` 73,
  `uq_activity_vision_progress` 1 879. `ix_outbox_events_unpublished` 68 392 lượt quét (vòng outbox 1 giây).
- **Kết nối Postgres**: 1 active + 19 idle / max 100.
- **`vision.request_rejected` (85)**: toàn bộ là `live_screen_stream` 422 — `session_busy` 54, `session_unavailable` 31
  (dashboard nối lại luồng màn hình khi phiên bận / đã đóng), không phải lỗi thao tác.
- **Event ồn có ai dùng không** (grep tests/docs/scripts): `uvicorn.access`, `api.request.completed`, `workflow.outbox.published`,
  `runner.step.completed`, `runner.evidence.*` không được test hay tài liệu nào nhắc; `vision.dom.page_text` chỉ được ADR-046 nhắc.
- Test Python không dùng SQLite (grep `sqlite` trong `tests/` = 0 file).

## 4d. Thời gian của một bước vision (7 ngày gần nhất, từ dữ liệu có sẵn)

| Đoạn | n | p50 | p95 | Nguồn |
|---|---|---|---|---|
| `operation.prepared` → `operation.executing` | 475 | 0.03 s | 0.06 s | `activity_events.occurred_at` |
| `operation.executing` → `operation.completed` (thao tác trình duyệt + chờ ổn định + chụp + lưu frame) | 475 | 4.66 s | 10.26 s | như trên |
| `operation.completed` → `operation.prepared` kế tiếp | 253 | 8.00 s | 19.91 s | như trên |
| trong đó `codex.queued` → `codex.completed` (chờ model) | 521 | 6.55 s | 10.36 s | như trên |

Phía worker (log playwright-worker, 9 thao tác): `operation_execute` p50 5.8 s, `dom_observation` p50 1.2 s,
`operation_prepare` p50 0.57 s, `operation_frame` p50 6 ms, `operation_ack` p50 4 ms.

Đọc số: một bước ~13 giây; chờ model ~6.5 s và thao tác trình duyệt ~4.7 s chiếm gần hết. Phần ghi log / event / audit
nằm trong ~0.3 s còn lại. Chưa có số đo thời lượng cho request API của control-plane (log hiện không ghi `duration_ms`).
Phiên vision 7 ngày gần nhất: 233 phiên, trung bình 31 dòng `activity_events`, trung bình 35 giây.

## 4e. Mốc còn so được sau plan (đo thêm khi soi plan, 7 ngày gần nhất)

Phase 4 ngừng ghi `operation.prepared` / `operation.executing`, nên hai dòng đầu của bảng 4d không đo lại được. Ba mốc dùng cho phase 7:

| Đoạn | n | p50 | p95 |
|---|---|---|---|
| `operation.completed` → `operation.completed` kế tiếp trong cùng phiên (chu kỳ một bước) | 253 | 11.37 s | 25.23 s |
| `codex.queued` → `codex.completed` | 521 | 6.55 s | 10.36 s |
| `operation_execute` ở log worker (so với `duration_ms` mới của `operation.completed`) | 9 | 5.8 s | — |

Dòng `activity_events` theo stage, 7 ngày gần nhất (233 phiên, khoảng 7 230 dòng, trung vị 15.5 dòng cho mỗi `operation.completed`):
`origin.observed` 2 139 · `codex.queued` 523 · `codex.started` 523 · `codex.validating` 523 · `codex.completed` 521 ·
`operation.prepared` 488 · `operation.executing` 488 · `operation.completed` 475 · `agent.step` 448 ·
`queued` 233 · `started` 233 · `completed` 217 · `edge.proposed` 149 · `locator.verified` 149 · `codex.image_requested` 73 · còn lại < 20.

Đọc số: với cách dùng hiện nay (agent loop), năm stage bị bỏ chiếm khoảng 18% số dòng và `origin.observed` chiếm 30%.
Mức giảm kỳ vọng của plan là 25% đến 40%, không phải 65% như tính trên toàn bộ dữ liệu từ tháng 8 (thời kỳ đó chế độ khám phá ghi nhiều `edge`, `locator`, `restore`).
Bốn stage `codex.*` (29% số dòng) được giữ theo phạm vi đã duyệt.

## 5. Các volume khác

loki-data 3.4 MB · grafana-data 53 MB · fluent-bit-buffer 74 KB · temporal-postgres-data 137 MB
