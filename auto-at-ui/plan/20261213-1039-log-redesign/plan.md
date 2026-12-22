---
title: "Thiết kế lại log của hệ thống và worker"
status: completed
created: 2026-12-13
slug: log-redesign
auto_continue: false
progress_url: "https://claude.ai/artifact/3HgvD5qcpLUh1pNKMxnPpX"
---

# Thiết kế lại log của hệ thống và worker

Trang phạm vi và luồng đã duyệt: https://claude.ai/artifact/2bmrjzwAU2xbVD81WycegF (nguồn: `impact.html`).
Số đo nền: `reports/survey/measurements.md`. Khảo sát: `reports/survey/be-developer.md`, `reports/survey/fe-developer.md`.

## Contract

**Outcome.** Mỗi lớp log có một việc, một người đọc và một giới hạn.

- Log stdout chỉ còn dòng của dự án; mỗi request một dòng có method, route, thời lượng; dòng lỗi có loại lỗi.
- Log tới được Loki trên máy này (engine Kiri).
- `activity_events` chỉ còn các mốc dashboard dùng; SSE chỉ đọc dòng mới.
- Đọc một frame không nạp cả snapshot phiên, không ghi audit.
- Job dọn artifact chạy được.

**Constraints.**

- Giữ redact và `correlation_id` (AGENTS.md mục "Required checks", điểm 6).
- Giữ contract `TestExecutionRequest` / `TestExecutionResult` (chỉ đổi giá trị mặc định của `ArtifactPolicy`, không đổi trường) và `EventEnvelope`.
- Giữ bất biến "frame đã lưu bền rồi mới đi tiếp" của vision trace v4.
- Không đổi schema, không migration.
- Chỉ `config.py` đọc biến môi trường; route không gọi database trực tiếp ngoài mẫu đang có; mỗi thay đổi hành vi kèm test.
- Python dùng `uv run …`.
- Cây làm việc đang có thay đổi chưa commit trên nhánh `feat/agent-live-display`; 5 file trong phạm vi đang sửa dở:
  `temporal_worker.py`, `claude_process.py`, `execute.ts`, `vision-dashboard.tsx`, `docker-compose.codex.yml`.
  Developer sửa chồng lên, không hoàn tác thay đổi sẵn có.

**Non-goals.**

- Không đổi thuật toán hay oracle của vision.
- Không thay Loki / Grafana bằng công cụ khác.
- Không xoá dữ liệu lịch sử trong `activity_events`, `audit_events`, frame vision (7,6 GB giữ nguyên theo ADR-006).
- Không thêm job dọn cho `activity_events`, `audit_events`, `outbox_events`.
- Không xử lý các điểm chậm không phải log: engine mới mỗi request (`persistence/session.py:23`), vòng outbox dựng client RustFS mỗi giây,
  `read_snapshot` mỗi thao tác, băm và đọc lại frame nhiều lần. Các điểm này để plan riêng sau khi có `duration_ms`.

**Acceptance criteria.**

1. Sau khi control-plane đã chạy ít nhất 10 phút và không tab dashboard nào mở, 60 phút liên tiếp ghi không quá 5 dòng JSON mức info (`docker logs --since 60m auto-at-ui-control-plane-1`). Nền: khoảng 700 dòng/giờ.
2. Mỗi request API (trừ `/healthz` trả dưới 400) cho đúng một dòng `api.request.completed` có `method`, `route` (mẫu đường dẫn), `path` (đường dẫn thật, không có query string), `status_code`, `duration_ms`, `correlation_id`; không còn dòng `uvicorn.access`. Với endpoint streaming, `duration_ms` là thời gian tới khi trả header.
3. Temporal-worker không còn dòng `httpx` mức info. Ở control-plane và temporal-worker, mọi dòng JSON `level=error` có `event` không bắt đầu bằng `uvicorn.` hay `temporalio.` đều có `error_type` (trừ dòng dự phòng `logging.serialization_failed`).
4. Sau một phiên agent loop trên fixture task-ui, truy vấn Loki `{service=~"auto-at-.+"} |= "<id phiên>"` cho ít nhất một dòng ở mỗi service: `auto-at-control-plane` (trường `path`), `auto-at-temporal-worker` (hai dòng vòng đời `vision.session.started` / `vision.session.finished`), `auto-at-playwright-worker` (trường `session_id`).
5. Trên cùng một task của fixture task-ui, chạy 3 phiên trước và 3 phiên sau khi sửa (`scripts/run_task_stability.py run … --repeat 3`): trung vị số dòng `activity_events` mỗi phiên giảm ít nhất 25%, và không còn dòng nào thuộc năm stage đã bỏ. Nền 7 ngày gần nhất: 31 dòng mỗi phiên; mức giảm kỳ vọng 25% đến 40%. Phase 4 tính mức giảm kỳ vọng từ ba phiên nền trước khi sửa; dưới 25% thì dừng hỏi user.
6. Timeline dashboard: `isVisionModelPending` cho kết quả đúng với chuỗi sự kiện mới; phiên lỗi có dòng lý do ở đầu; `operation.completed` hiện thời lượng (ba điều này kiểm bằng unit test của model); ảnh chụp bốn loại phiên (đang chạy, thành công, lỗi, phiên cũ) không vỡ bố cục.
7. Mỗi nhịp SSE chỉ truy vấn các dòng mới hơn mốc đã gửi (test khẳng định `after` được truyền; trên stack thật mỗi dòng trong database của một phiên xuất hiện đúng một lần trong luồng, so theo id, với hai người xem cùng lúc).
8. Sau 5 lần `GET …/operation-frames/{id}`, `select count(*) from audit_events where action='vision.operation_frame_read'` không đổi; unit test khẳng định `read_frame` không gọi `snapshot`.
9. Job dọn artifact: một vòng ghi đúng một dòng `artifact.retention.completed` có `deleted_count` và `failed_count = 0`, không có `artifact.retention.failed` trong vòng đó, và số dòng quá hạn trước trừ sau bằng `deleted_count`. Không đòi xoá hết trong một vòng (mỗi vòng tối đa 100 dòng).
10. Mọi service khai báo trong `docker-compose.yml`, `docker-compose.codex.yml`, `docker-compose.agent-loop.yml`, `docker-compose.spool-volume.yml` có `logging.options.max-size` (test đọc YAML). Nếu engine Kiri bỏ qua tuỳ chọn này thì ghi rõ "đạt ở mức cấu hình, không đo được trên Kiri".
11. Run pass với policy mặc định không sinh trace và video; run hỏng vẫn có đủ (so `artifacts.kind` của một run pass và một run hỏng trên fixture task-ui).
12. `uv run ruff check .`, `uv run pytest`, test của `workers/playwright` và `apps/dashboard`: không có test hỏng mới so với mốc lấy trước phase 1 (`reports/phase-01/test-baseline.md`).

## Quyết định của user (2026-12-13)

| Câu hỏi | Quyết định |
|---|---|
| Dòng thao tác trên timeline | Chỉ giữ `operation.completed` (và các trạng thái kết thúc khác); bỏ `operation.prepared`, `operation.executing` |
| Audit khi đọc frame | Ngừng ghi `vision.operation_frame_read`; giữ audit cho thao tác thay đổi dữ liệu |
| Trace, video khi run pass | Chỉ giữ khi run hỏng; ảnh chụp cuối vẫn giữ khi pass. Plan đặt một ngoại lệ chờ user xác nhận: run kiểm chứng bản nháp (`generation.py:377`) vẫn giữ trace khi pass |

Mặc định user không phản đối: không đụng frame vision; không thêm job dọn cho ba bảng log; sửa và giữ bật stack Loki / Grafana / fluent-bit.

## Phase

| # | Tên | Trạng thái | Phụ thuộc | Owner | QA |
|---|---|---|---|---|---|
| 1 | [Log stdout của control-plane, temporal-worker, bridge](phase-01-stdout-python.md) | completed | — | be-developer | required |
| 2 | [Worker Playwright: log và mặc định bằng chứng](phase-02-worker-evidence.md) | completed | — | both | required |
| 3 | [Ống thu log tới Loki](phase-03-log-pipeline.md) | completed | 1, 2 | be-developer | required |
| 4 | [Sự kiện tiến độ và audit phía server](phase-04-activity-audit.md) | completed | — | be-developer | required |
| 5 | [Timeline và nhịp làm mới của dashboard](phase-05-dashboard.md) | completed | 4 | fe-developer | required |
| 6 | [Sửa job dọn artifact](phase-06-retention-job.md) | completed | 1, 4 | be-developer | required |
| 7 | [Đo lại, ADR, hồi quy](phase-07-measure-adr.md) | completed | 1–6 | both | required |

Mỗi file code thuộc đúng một phase. Ngoại lệ có chủ đích, đều được che bởi phụ thuộc tuần tự: phase 6 được sửa `temporal_worker.py` (phase 1) và `repositories.py` (phase 4) nếu nguyên nhân lỗi nằm ở đó; phase 7 sửa `README.md` (phase 3 đã sửa), `docs/graphs/*` và đóng dấu lại `benchmark/vision/codex/manifest.json`.

Rút khỏi thiết kế sau khi soi plan (2026-12-13): đổi cách chống trùng của `activity_events` sang `ON CONFLICT` (không phục vụ tiêu chí nào; số dòng đã giảm nên lợi ích nhỏ) và việc dừng hỏi `/vision/providers` khi tab ẩn (đo thật chỉ 37 request trong 9 giờ).

## Điểm dừng bắt buộc khi cook

- Trước phase 1: phiên chính chạy toàn bộ test một lần và lưu kết quả vào `reports/phase-01/test-baseline.md` (cây làm việc đang có thay đổi chưa commit; mốc này tách lỗi sẵn có khỏi lỗi do plan). pytest trên host cần Postgres của stack đang chạy và `--basetemp` trỏ vào thư mục ghi được.
- Phase 6: dừng hỏi user trước lần chạy đầu tiên xoá artifact thật (3 703 dòng quá hạn, mỗi vòng một giờ xoá tối đa 100 dòng, tức khoảng 38 giờ mới hết; không hoàn tác được).
- Phase 7: chạy trên mongchiton.vn chỉ khi user đồng ý (production, chỉ đọc). Không chạy gì trên `localhost:1000` (makemoney là app thật).
- Rebuild container dùng chung (`control-plane`, `temporal-worker`, `playwright-worker`, `fluent-bit`, `loki`) do phiên chính làm, không giao agent nền.

## Đã chuẩn bị cho AFK

Ghi 2026-12-13 trước khi mở driver (user có mặt, đã trả lời các câu hỏi):

- **Quyết định của user cho lượt AFK:**
  - Phase 6: user trả lời "theo đề xuất của bạn mà làm" cho phương án *Duyệt trước cho xoá* — sau khi sửa job, dựng lại `temporal-worker` và để job xoá tối đa 100 dòng quá hạn mỗi giờ (3 703 dòng, khoảng 38 giờ; dừng `temporal-worker` là dừng xoá). Không đổi `retain_days`, không đổi chính sách ADR-006. Điểm dừng ở bước 5 của phase 6 coi như đã được duyệt cho đúng phạm vi này; vẫn dừng nếu phát hiện benchmark vision đọc lại artifact sắp xoá từ RustFS.
  - Phase 7: user cho phép chạy `mongchiton.vn` chỉ đọc (production, cờ tắt). Không chạy gì trên `localhost:1000`. Guard AFK chặn production thì phase 7 ghi `blocked`, không nới guard.
  - Ngoại lệ phase 2 (`generation.py:379` giữ trace khi pass cho run kiểm chứng bản nháp) chưa được user xác nhận: giữ nguyên như đã làm.
- **Phase 3 xong (AFK, 2026-12-13):** leader-r1 PASS, qa-r2 PASS (phần đo được); KHÔNG ĐO: phiên agent loop, ảnh Grafana, max-size trên Kiri, mặc định trên Docker — phase 7 kiểm. `qa/phase-03/test-report.md` bị r1 và r2 cùng ghi, xem `reports/phase-03/qa-r2.md` làm chuẩn.
- **Stack local đã chạy** với cấu hình phase 1-3: `control-plane`, `temporal-worker`, `playwright-worker`, `dashboard`, `fluent-bit` (Kiri, `kiri_raw`), `loki`, `temporal` đã dựng lại; `.env` đã có `CONTAINER_LOG_DIR`, `CONTAINER_LOG_GLOB`, `CONTAINER_LOG_PARSER`. `claude-bridge` chưa rebuild (đổi log bridge của phase 1 chỉ có tác dụng sau rebuild; làm ở phase 7).
- Lệnh dựng stack: `export CLAUDE_BRIDGE_TOKEN_DIR=C:/Users/hen/.auto-at/claude-bridge-secrets` rồi `docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude up -d --build <service>`. Docker đang là engine Kiri; thiếu pipe `//./pipe/kiri` thì chạy `Start-Process "$env:LOCALAPPDATA\Kiri\kiri-win.exe" -ArgumentList '--background'`.
- Loki: cổng 3100 trên host là lore-admin; truy vấn Loki bằng `docker exec auto-at-ui-loki-1 wget -qO- 'http://localhost:3100/loki/api/v1/query?...'`. Truy vấn `{service!~"auto-at-.+"}` một mình trả 400 (Loki cần ít nhất một matcher dương): dùng `{service=~".+"} !~ ...` hoặc đếm theo `sum by (service)`.
- pytest trên host: `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/<thư mục mới> -p no:cacheprovider`; DB test cần `docker run --rm -d --name agent-task-fixture-postgres -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55437:5432 postgres:17-alpine` (dừng sau khi dùng). Cả bộ mất khoảng 48 phút; chạy tách khỏi phiên nếu cần (tiến trình nền trong phiên có thể bị dọn). Mốc: `reports/phase-01/test-baseline.md`.
- Cây làm việc có thay đổi chưa commit không thuộc plan: không commit trong lượt này.
- Phase 4 có dòng "cổng": nếu mức giảm `activity_events` kỳ vọng dưới 25% thì dừng, ghi `blocked`.
