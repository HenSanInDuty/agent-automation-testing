---
title: "Tab Log, ClickHouse thay Loki"
status: completed
created: 2026-12-17
slug: log-tab
auto_continue: false
progress_url: "https://claude.ai/artifact/3BkHdnFmxCqgWmyi3phQfc"
---

# Tab Log, ClickHouse thay Loki

Trang phạm vi và luồng đã duyệt (bản 2): https://claude.ai/artifact/Esv5pGC2V6pZw7YCzUHt7y (nguồn: `impact.html`).
Khảo sát: `reports/survey/be-developer.md`, `fe-developer.md`, `clickhouse.md`. Quyết định của user trong lúc lập plan: `reports/survey/user-decisions.md`.
Plan trước (không sửa): `plan/20261213-1039-log-redesign/` (7/7 phase, chưa commit). Plan này ghi đè quyết định "đích log là Loki" và "không thay Loki / Grafana" của plan đó và của ADR-051.

## Contract

**Outcome.**
1. Log của mọi service vào ClickHouse (thay Loki), truy vấn được theo phiên.
2. Người dùng mở một phiên vision trên dashboard, bấm tab Log và thấy log của đúng phiên đó cạnh timeline, không cần Grafana hay `docker exec`.
3. Phiên hoặc run hỏng luôn hiện nguyên nhân bằng câu chữ rõ, lấy từ DB, không phụ thuộc log.
4. Loki và Grafana bị gỡ sau khi user thử xong.

**Constraints.**
- Giữ fluent-bit và logic của `redact.lua`. Log lọc theo tenant bằng kiểm quyền Postgres (dòng log không mang tenant).
- Reader ClickHouse chỉ-đọc (`readonly=1`), có giới hạn thời gian, bộ nhớ, số dòng; truy vấn có tham số, không ghép chuỗi.
- Theo `AGENTS.md`: layer một chiều `main / config / api / application / domain / infrastructure`; `config.py` là nơi duy nhất đọc env; test kèm thay đổi hành vi.
- Không production, không `localhost:1000` (makemoney là app thật). Không dependency Python mới (dùng `httpx` đã có).
- Không đụng container của stack khi khảo sát; rebuild và dừng thử container dùng chung do phiên chính làm.

**Non-goals.**
- Không di trú dữ liệu Loki cũ. Không viết Lua mới. Không dùng `clickhouse-connect`.
- Không nhận SQL hay LogQL từ client. Không tìm log tuỳ ý toàn hệ thống qua API.
- Không tab Log riêng cho trang run. Không đổi timeline ngoài chỗ gắn tab.
- Không đổi cách `safe_failure_reason` được ghi, chỉ cách nó được hiển thị.
- Không sửa plan cũ `plan/20261213-1039-log-redesign/`.

**Acceptance criteria.** (đã viết lại theo soi plan của qa, `reports/plan-review/qa.md`)
1. **Ống ghi.** Trên một đoạn log cố định (từ mốc t0 đến t1) của 4 service, `count()` theo `service` trong `logs.app_logs` bằng số dòng first-party mà script đếm độc lập trên chính file log (chênh lệch 0; mỗi service có ít nhất 1 dòng). Độ trễ `ingested_at - ts` trên ít nhất 500 dòng (loại dòng có `ts` rơi về `ingested_at`): trung vị dưới 3 giây, p95 dưới 10 giây. Dòng mang `Authorization`/`token`/`Bearer ...` trong bảng chỉ còn `[REDACTED]`.
2. **ClickHouse chết.** Dừng 30 giây: sau khi bật lại `count()` = `uniqExact(seq)` = số dòng đã phát (không mất, không trùng). Dừng 12 phút: fluent-bit không restart (`RestartCount` không đổi), RSS không quá baseline + 100 MiB, thư mục buffer không quá 256 MiB, log fluent-bit cho thấy chunk bị bỏ sau hết retry (kỳ vọng sau 4 đến 10 phút), Loki vẫn nhận dòng mới suốt thời gian đó, và sau khi bật lại dòng mới vào ClickHouse trong 30 giây.
3. **Route và tenant.** `GET /api/v1/vision/explorations/{id}/logs` trả dòng của đúng phiên cho đúng tenant. Tenant khác, project khác, service principal, id không tồn tại: 404 với body giống nhau từng byte (trừ header `X-Correlation-Id`) và ClickHouse không bị gọi. Id không phải UUID: 422 trước khi chạm DB hay ClickHouse.
4. **Trường và nội dung.** Mọi dòng trả về: khoá của `fields` thuộc danh sách cho phép (so sánh tập hợp), giá trị là số/chuỗi/bool/null, `event` khớp `^[a-z0-9_.]{1,80}$`; không dòng nào có `event == "api.request.completed"`; `message` và mọi chuỗi không chứa `tenant_id`, `project_id`, token Bearer, đường dẫn `/api/v1/...` (quét trên ít nhất 500 dòng thật); không `body` thô. Trên phiên có thao tác hỏng và job bridge (có thể gieo dòng thử): thấy ít nhất 1 dòng `vision.operation.failure_stage` và 1 dòng có `job_id` của bridge.
5. **Giới hạn và lỗi.** (a) `limit` mặc định 500, tối đa 1 000, ngoài `[1, 1000]` trả 422; `truncated` đúng khi và chỉ khi có hơn `limit` dòng (1 000 dòng: false; 1 001: true); kết quả là các dòng mới nhất. (b) Cửa sổ = `[max(created_at - 30 s, now - 30 ngày), end]` với `end` là `now` nếu phiên đang queued/running, ngược lại `updated_at + 120 s`; phần dài quá 24 giờ bị cắt ở phía đầu (giữ phần mới nhất); `after` chỉ làm `start` tăng. Phiên có `updated_at` quá 30 ngày: 200, `items: []`, `retention_exceeded: true`. (c) User `log_reader`: `INSERT`, `DROP`, `SELECT` từ `system.*` đều bị từ chối; `SHOW CREATE TABLE logs.app_logs` có `TTL ... 30 DAY`. (d) ClickHouse dừng: 503 `detail.code = log_store_unavailable` + `Retry-After: 5` trong dưới 8 giây (đo 5 lần, lớn nhất dưới 8 giây); trong lúc đó `GET /healthz` và `GET /api/v1/vision/explorations/{id}` vẫn 200.
6. **Dashboard.** Chưa mở tab Log (kể cả đã mở Technical details): 0 request `/logs` trong 60 giây. Phiên đang chạy mở tab Log: 1 request khi mở rồi cách nhau ít nhất 15 giây (đếm bằng `page.clock` trên 60 giây: tối đa 5 request kể cả lần mở); tab trình duyệt ẩn hoặc rời trang: 0 request thêm; phiên chuyển sang xong: đúng 1 request cuối khoảng 8 giây sau rồi dừng. Đứng ở tab Log, nội dung tab Progress vẫn đổi theo sự kiện timeline mới trong dưới 5 giây. Mỗi trạng thái (loading, rỗng x3, 503, không quyền, bị cắt bớt, làm mới thất bại) có một case Playwright với assert chữ cụ thể.
7. **Nguyên nhân hỏng.** Mọi giá trị `safe_failure_reason` lấy bằng SELECT lúc cook (ghi số lượng và danh sách vào `run-investigation.md`) hiện câu chữ không rỗng, khác câu chung "Check the exploration report", và mỗi câu đối chiếu được với nơi backend phát ra mã (bảng mã → file:dòng). Mã không có trong bảng hiện dạng mã đã định dạng, không phải câu chung. Run `failed`/`errored`: nếu điều tra ra (a) hoặc (b) thì trang `/runs/[id]` hiện ít nhất một dòng nguyên nhân cho 3 run `failed` và 2 `errored` mẫu; nếu ra (c) thì AC này chỉ áp dụng cho phiên vision và plan dừng chờ user.
8. **Gỡ Loki và Grafana.** `docker compose` (đủ 4 file `-f` và `--profile claude`) `config -q` exit 0 và không còn `loki`/`grafana` dưới `services`/`volumes`; fluent-bit chỉ còn output ClickHouse; không còn `observability/loki/`, `observability/grafana/`, biến `GRAFANA_*` trong repo; `grep -rIl -i -E "loki|grafana"` (loại `.git node_modules .venv .pytest-artifacts .pytest_cache .next tmp plan qa`) chỉ trả các file trong danh sách cho phép ghi ở `reports/phase-06/` (ADR lịch sử 016, 017, 051, 052; file benchmark lịch sử).
9. **Chất lượng.** `uv run ruff check .` chỉ còn lỗi cũ `benchmark/vision/accuracy/run.py:292`; pytest: 4 file mới/sửa của plan, `tests/test_codex_bridge_benchmark.py` và các file test trong `hgraph impact` của `config.py`, `router.py`, `repositories.py` chạy được (không có test bị `skipped` do thiếu Postgres fixture; kiểm số `skipped = 0`); `npm test` pass không ít hơn baseline cộng số test mới, `tsc` và `eslint` exit 0; bộ Playwright `vision-dashboard.spec.ts` qua harness không fail thêm so với baseline; `hgraph check` exit 0 và mọi file mới (`git status --short`, mục `??`) có trong graph.

**Quyết định thiết kế chốt khi soi plan** (không đổi phạm vi đã duyệt):
- Truy vấn lấy các dòng **mới nhất**: `ORDER BY ts DESC LIMIT limit+1`, đảo lại thành tăng dần trước khi trả.
- `after` là bao gồm (`ts >= after`) cộng nhìn lại 5 giây, client khử trùng theo `id` (dòng đến muộn do độ trễ ghi 0,6 đến 3 giây không bị bỏ sót). `id` = băm của `ts` (mili giây) + `body`, thêm hậu tố thứ tự khi hai dòng giống hệt nhau.
- Tham số thời gian gửi dạng `YYYY-MM-DD hh:mm:ss.fff` kiểu `DateTime64(3, 'UTC')`.
- Phản hồi ClickHouse quá 8 MB: 503 `log_query_too_heavy` (không cắt im lặng).
- Config chỉ thêm `clickhouse_url`, `clickhouse_reader_user`, `clickhouse_reader_password`; thời gian chờ, số dòng tối đa, số ngày giữ là hằng số trong `domain/log_lines.py` (số ngày giữ có test đối chiếu với `init.sql`).

## Các phase

| # | Tên | Owner | Phụ thuộc | QA | Trạng thái |
|---|---|---|---|---|---|
| 1 | Nguyên nhân hỏng từ DB | fe-developer | không | bắt buộc | completed |
| 2 | Ống ghi, bảng ClickHouse, compose | be-developer | không | bắt buộc | completed (nợ: chưa thử chạm trần buffer, làm ở phase 6) |
| 3 | Endpoint đọc log | be-developer | 2 | bắt buộc | completed |
| 4 | Model, kiểu dữ liệu, API của dashboard | fe-developer | 3 | bỏ | completed |
| 5 | Panel và tab Log | fe-developer | 3, 4 | bắt buộc | completed (điểm dừng: chờ user thử tab Log) |
| 6 | Gỡ Loki và Grafana, tài liệu, hồi quy | be-developer | 1 đến 5 và điểm dừng | bắt buộc (cuối) | completed |

Ngoại lệ có chủ ý cho quy tắc "mỗi file một phase": `docker-compose.yml`, `.env.example`, `observability/fluent-bit/fluent-bit.conf`, `tests/test_observability_compose.py`, `docs/adr/052-...` (phase 2 và 6); `docs/graphs/vision-dashboard.md` (phase 4 và 5); `docs/graphs/vision-exploration.md` (phase 3 và 6); `docs/graphs/observability-logs.md` (phase 3 tạo, phase 6 sync); `docs/graphs/README.md` (hgraph tự sinh); `benchmark/vision/codex/manifest.json` (phase 5 và 6, restamp sau khi sửa spec). Các phase chạy tuần tự và sửa các đoạn khác nhau.

## Quyết định đã duyệt (artifact mục K, 2026-12-17)

1. Mọi thành viên có quyền đọc project của phiên xem được tab Log; service principal bị từ chối; API chỉ trả trường trong danh sách cho phép, không trả `body`.
2. Loại mọi dòng `api.request.completed` khỏi tab (mất dòng 4xx của control-plane; `api.request.failed` và `vision.request_rejected` vẫn còn).
3. Loki chạy song song với ClickHouse (fluent-bit hai output) cho tới điểm dừng sau phase 5; không di trú dữ liệu Loki cũ; xoá volume Loki ở phase 6 sau khi hỏi lại user.
4. fluent-bit: `Retry_Limit 10`, `scheduler.cap 60` (bỏ chunk sau khoảng 10 phút ClickHouse chết), `storage.total_limit_size 256M`.
5. Nguyên nhân hỏng của run nằm trong phạm vi, làm bằng bước điều tra rồi hiển thị ở phase 1; nếu phải đổi cấu trúc lưu kết quả run thì dừng và hỏi user.
6. User tự commit plan log-redesign trước khi cook (phiên này không tự commit). Cây hiện có 201 mục thay đổi chưa commit lẫn nhiều plan: user quyết phạm vi commit; chưa commit thì phải xác nhận rõ chạy trên cây bẩn.

Mặc định đã chọn: chỉ phiên v4 có tab Log; tự làm mới mỗi 15 giây khi phiên đang chạy, tab đang hiện và trang visible; log của bridge Codex/Claude có trong tab (nhờ `job_id` lấy từ Postgres).
Đã cắt khỏi phase 2 (artifact mục L, đề nghị cắt): `non_replicated_deduplication_window`. Giữ: nút "chỉ xem warning và error" và "sao chép NDJSON" (chưa có yêu cầu cắt).

## Điểm dừng bắt buộc khi cook

- **Trước khi cook (điều kiện cứng):** user đã commit (hoặc xác nhận bằng lời chạy trên cây bẩn); phiên chính chạy baseline các test liên quan và lưu vào `reports/phase-01/test-baseline.md` (cây đang có thay đổi chưa commit; mốc này tách lỗi sẵn có khỏi lỗi do plan). Không chạy cả bộ pytest (khoảng 48 phút). Nếu cây chưa commit, mọi phase đọc `git diff` của từng file bẩn trước khi sửa chồng.
- **Trong phase 1:** nếu điều tra run cho thấy phải đổi cấu trúc lưu kết quả run, dừng ghi `NEEDS_USER_INPUT`.
- **Sau phase 5:** user thử tab Log trên stack local. Chưa đồng ý thì không vào phase 6.
- **Trong phase 6:** xoá volume và image Loki, Grafana không hoàn tác được; hỏi lại user ngay trước lệnh đó.
- Rebuild container dùng chung (`fluent-bit`, `clickhouse`, `control-plane`, `dashboard`) và dừng thử `clickhouse` để QA do phiên chính làm, không giao agent nền.

## Ghi chú môi trường (từ plan trước, đã kiểm)

- Docker là engine Kiri. Thiếu pipe `//./pipe/kiri` thì chạy `Start-Process "$env:LOCALAPPDATA\Kiri\kiri-win.exe" -ArgumentList '--background'`.
- Lệnh dựng: `export CLAUDE_BRIDGE_TOKEN_DIR=C:/Users/hen/.auto-at/claude-bridge-secrets` rồi `docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude up -d --build <service>` (chạy trong `auto-at-ui/`).
- Cổng host: 3100 là lore-admin, 3001 là Grafana, 9000 là RustFS, 7000 control-plane, 3000 dashboard. ClickHouse không publish cổng; xem tay bằng `docker compose exec clickhouse clickhouse-client`.
- pytest trên host: `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/<thư mục mới> -p no:cacheprovider`; test cần DB dùng `docker run --rm -d --name agent-task-fixture-postgres -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55437:5432 postgres:17-alpine` (dừng sau khi dùng).
- hgraph chạy trong `auto-at-ui/`; dùng `hgraph check` và đọc exit code trực tiếp (không qua pipe); không dùng `--changed` (cây bẩn làm nó báo sai).
- Đăng nhập dashboard khi QA: dùng mock `/auth/me` như `plan/20261213-1039-log-redesign/reports/phase-05/` (không có mật khẩu thật cho agent).
- Ảnh chụp QA có thể chứa id nội bộ: không đính vào báo cáo công khai.
- Ảnh ClickHouse thử nghiệm: `clickhouse/clickhouse-server:26.8.51` (281 MB) còn trên máy. File thử nghiệm trong scratchpad của phiên lập plan (`ch/init.sql`, `users.xml`, `users_env.xml`, `lowmem.xml`, `fb/fluent-bit.conf`) có thể đã bị dọn: nội dung đầy đủ nằm trong `reports/survey/clickhouse.md` mục 1, 3.1 và 6.

## Giữ nguyên như cũ ở những điểm dễ kỳ vọng sẽ đổi

- Log stdout vẫn là lớp 1 (ADR-051): `docker logs` dùng được kể cả khi ClickHouse chết.
- fluent-bit, parser `kiri_raw`/`docker`, `first_party_json` và logic `redact.lua` không đổi.
- Cách `safe_failure_reason` được ghi không đổi; chỉ phần hiển thị.
- `GET /vision/explorations/{id}` và timeline hiện có không đổi.
- Dòng log của control-plane `api.request.completed` vẫn được ghi ra stdout và vào ClickHouse; chỉ tab Log lọc chúng ra.
- Cô lập tenant vẫn do Postgres kiểm quyền; ClickHouse không có label hay cột tenant.
