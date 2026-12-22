STATUS: DONE (B1: bước 1, 3, 4, 5, 6 xong; bước 7, 8 để phiên chính; còn 3 điểm ghi ở "Việc còn mở")

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (đọc nguyên văn; `code-standards.md` chỉ là chỉ mục trỏ về `AGENTS.md`). Cả hai: 0 lần nhắc Loki/Grafana, nên không có `CONVENTION_CHANGE`. Không có `docs/api-conventions.md` trong repo; phase này không đổi API.
- graphs: `observability-logs`, `vision-exploration` (đọc trước và `hgraph sync --apply` sau)
- blast radius: `hgraph impact --max 0` của `config.py`, `router.py`, `repositories.py`: 19 file phụ thuộc, 204 file bị phụ thuộc (125 file test). Phase 6 không sửa file Python sản phẩm nào, nên đây là hồi quy chứ không phải blast radius thật.
CONTEXT_CHECK: ok

## Impact inventory

- Database: không đụng (Postgres và ClickHouse không đổi; `init.sql` không sửa).
- Container, volume, image, `.env` thật: không đụng (container loki/grafana phiên chính đã `docker rm -f`). Docker tôi dùng: `docker compose ... config -q`, `config --services`, `config --volumes` (không in giá trị), và một container `agent-task-fixture-postgres` (cổng 55900) cho pytest, đã dừng cuối phiên.
- Caller đổi chữ ký: không có. Public contract: biến `GRAFANA_PORT`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD` biến mất khỏi compose và `.env.example`; cổng host 3001 không còn.
- Cây git bẩn: đọc `git diff` của `docker-compose.yml`, `.env.example`, `fluent-bit.conf`, `test_observability_compose.py`, `manifest.json` trước khi sửa chồng. Không `checkout/restore/stash`.

## File đã đổi (mỗi file một dòng lý do)

| File | Việc |
|---|---|
| `observability/fluent-bit/fluent-bit.conf` | bỏ `[OUTPUT] loki`; chỉ còn output `http` ClickHouse; chú thích đổi theo (CRLF giữ nguyên) |
| `observability/fluent-bit/redact.lua` | chỉ chú thích `:4-5`: "proceed to ClickHouse ... cannot reach the log table"; logic không đổi |
| `docker-compose.yml` | xoá service `loki`, `grafana`, volume `loki-data`, `grafana-data`, `depends_on: loki` của fluent-bit (còn `clickhouse`) |
| `.env.example` | xoá khối `GRAFANA_*` (3 khoá + chú thích) |
| `observability/loki/` (2 file), `observability/grafana/` (4 file) | xoá (đã commit, sạch; user đồng ý) |
| `tests/test_observability_compose.py` | viết lại assert Loki/Grafana; thêm `test_loki_and_grafana_are_gone_from_compose_env_and_the_tree` (4 file compose không còn service/volume/depends_on loki, grafana; `GRAFANA_` không còn trong compose và `.env.example`; hai thư mục không tồn tại); output fluent-bit `== {"http"}`; chuỗi comment mới của `redact.lua`; `depends_on` của fluent-bit `== {"clickhouse"}`; bỏ `import json` |
| `workers/playwright/src/vision-observability.spec.ts` | `:12` tên test: "carry the log envelope" |
| `benchmark/vision/codex/manifest.json` | restamp đúng một băm (`vision-observability.spec.ts`), băm bằng `read_text` chuẩn hoá; mọi nguồn khác khớp (kiểm bằng script cùng cách băm với `test_codex_bridge_benchmark.py:40`) |
| `README.md` | mục log: ClickHouse + tab Log + lệnh `docker compose exec -T clickhouse clickhouse-client -q "SELECT ... correlation_id = '<id>'"`; bỏ lệnh `wget` Loki |
| `docs/operations.md` | `:3,5,7,19,27-29`; câu "không dựng truy vấn log từ id" thành "id phiên chỉ truy vấn qua route có kiểm quyền (tab Log)" |
| `docs/vision-agent-operations.md` | mục "Investigate worker failures in the Log tab"; hai truy vấn LogQL thành `clickhouse-client`; bỏ nhắc Grafana/Loki |
| `docs/codex-local-bridge.md` | truy vấn handoff đổi sang tab Log / `clickhouse-client` (cột `session_id` có thật: `codex_batch.py:152`) |
| `docs/adr/052-clickhouse-log-store.md` | status accepted (2026-12-18); số đo phase 2-3 vào bảng "Measurements"; hệ quả thật (F-1, F-2 phase 2; F-2 phase 3); mục "Open until phase 6" thành "Left to the operator" |
| `docs/adr/051-log-design.md` | thêm đúng một dòng "Superseded in part by ADR-052 ..." sau tiêu đề (file đã commit, không phải `??` như phase file ghi) |
| `docs/graphs/observability-logs.md` | một câu mô tả "Loki còn chạy song song" thành "kho log cũ đã gỡ"; phần auto do `hgraph sync --apply` |
| `docs/graphs/vision-exploration.md`, `docs/graphs/README.md` | `hgraph sync vision-exploration --apply`, `hgraph sync observability-logs --apply` (file `README.md` do hgraph tự sinh) |
| `plan/.../reports/phase-06/{grep-and-allowlist.md, ops-todo.md, be-developer-r1.md}` | báo cáo |

Lưu ý định dạng: nhiều file trộn CRLF/LF (`operations.md` 5/48 dòng CRLF, `README.md` CRLF, compose và ADR LF). Tôi giữ đúng kiểu đang có từng dòng (kiểm bằng Python, không dùng `grep -c $'\r'` vì MSYS grep đếm sai).

## Kết quả kiểm tra (output thật)

**Ruff** `uv run ruff check .`: 1 lỗi, đúng lỗi cũ: `E501 benchmark\vision\accuracy\run.py:292:101`. (Lần đầu có 2 lỗi mới của test tôi viết, UP034 và E501, đã sửa.)

**Compose** (4 `-f` + `--profile claude`, `CLAUDE_BRIDGE_TOKEN_DIR` đặt):
```
docker compose ... config -q                    -> exit 0
config --services: artifact-init temporal-postgres temporal postgres redis rustfs rustfs-init spool-init control-plane dashboard clickhouse benchmark-target task-target temporal-ui claude-bridge fluent-bit playwright-worker temporal-worker
config --volumes:  temporal-postgres-data fluent-bit-buffer execution-artifacts rustfs-data redis-data clickhouse-data codex-jobs postgres-data
grep -c -i -E "loki|grafana" trên cả hai danh sách -> 0 và 0
```

**pytest** (Postgres fixture `postgres:17-alpine` cổng 55900 + plugin `qa/tools/pgport_rewrite.py`, vì 55437 nằm trong dải loại trừ của Windows; mọi lệnh `CODEX_BRIDGE_ENABLED=false`, `-p no:cacheprovider`, `--basetemp` mới):

| Nhóm | Kết quả |
|---|---|
| G1 = `test_observability_compose`, `test_clickhouse_log_reader`, `test_session_logs`, `test_vision_logs_routes`, `test_codex_bridge_benchmark` | **202 passed, 3 skipped** (3 skip = `test_codex_bridge_benchmark.py:59` x1, `:145` x2, "run in offline harness image", đã biết). `test_observability_compose` riêng: 11 passed. |
| Impact 0 (22 file) | 689 passed, 14 skipped |
| Impact 1 (22 file) | 572 passed, 19 skipped, 2 xfailed |
| Impact 2 (22 file) | 726 passed, 4 skipped, 2 xfailed |
| Impact 3 (22 file) | 192 passed, 1 skipped |
| Impact 4 (22 file, `test_vision_agent_loop.py` .. `test_vision_results.py`) | lần 1 bị `timeout 525` cắt ở 54%: 426 dấu chấm, 0 F/E (chưa có kết quả tổng); CHẠY LẠI nửa sau, xem dòng dưới |
| Impact 5 (10 file, `test_vision_routes.py` .. `test_worker_progress.py`) | 106 passed |

Impact 4 KHÔNG hoàn tất: lần 1 (22 file) bị cắt ở `timeout 525` sau 426 test pass, 0 F/E; lần 2 (11 file cuối của nhóm, `test_vision_operation_failure_stage.py` .. `test_vision_results.py`, `timeout 330`) bị cắt (exit 124) sau 63 pass + 1 xfail, 0 F/E. Có một file chậm trong nhóm này mà tôi chưa xác định; không có tín hiệu lỗi nhưng cũng không có dòng tổng `N passed`. Phần chưa có kết quả tổng nên coi là CHƯA CHẠY XONG: phiên chính chạy lại từng file của nhóm này nếu cần (`test_vision_agent_loop.py`, `test_vision_agent_loop_qa.py`, `test_vision_agent_task_assessment.py`, `test_vision_event_processor.py`, `test_vision_executor.py`, `test_vision_handoff_repository.py`, `test_vision_live_persistence.py`, `test_vision_locator_pipeline.py`, `test_vision_migration_compatibility.py`, `test_vision_model_batch.py`, `test_vision_operation_failure_stage.py`, `test_vision_operation_repository.py`, `test_vision_operation_transport.py`, `test_vision_page_batch.py`, `test_vision_policy.py`, `test_vision_policy_persistence.py`, `test_vision_policy_routes.py`, `test_vision_progress.py`, `test_vision_provider_integration.py`, `test_vision_provider_submission.py`, `test_vision_reload.py`, `test_vision_results.py`). Phase 6 không sửa mã Python sản phẩm; các file này không đọc compose, fluent-bit hay `.env.example`.

Tổng các nhóm đã có dòng tổng: 202 + 689 + 572 + 726 + 192 + 106 = 2 487 passed, 0 failed, 0 error; 3 + 14 + 19 + 4 + 1 + 0 = 41 skipped; 4 xfailed.

Danh sách file test đã dùng: `reports/phase-06/` không lưu từng chunk; nguồn là `hgraph impact --max 0 apps/control-plane/config.py apps/control-plane/api/v1/router.py apps/control-plane/infrastructure/persistence/repositories.py`, lấy mọi `tests/*.py` ở mục "Bị phụ thuộc" (125 file), trừ `tests/fixtures/*` và `tests/vision_trace_fixtures.py` (không phải file test) và 5 file của G1 (chạy riêng). Dài hơn danh sách 68 file của phase 3 vì hgraph index nay rộng hơn.

Về `skipped` (đã đọc từng dòng `-rs`): không skip nào do thiếu Postgres fixture. Skip còn lại đều do nền tảng hoặc điều kiện cố ý: 3 do harness image (`test_codex_bridge_benchmark`, như dặn), và ở nhóm impact: "bridge process runs in the Linux container" (9), "claude -p is Linux-only" (1), "Linux Compose producer flock contention" (1), "symlink adversary checked in Linux image" (1), "contract refuses this payload before it can reach the renderer" (4), "CHECKLIST_SAMPLE_XLSX is not set" (1), "set RUSTFS_STRESS=1" (1). Phiên chính nhận xét: đề bài "mọi skip khác phải bằng 0" không đạt nếu tính nguyên văn các skip nền tảng Linux này; chúng đã xuất hiện ở baseline phase 3 (`regression-summary.md`: 4 skip, trong đó flock). Tôi không đổi test để loại chúng.

**Dashboard** (`apps/dashboard`): `npm test`: `tests 287, pass 287, fail 0, skipped 0` (baseline 287, phase 6 không thêm test dashboard); `npx tsc --noEmit`: exit 0, không output; `npx eslint .`: exit 0, không output.

**Graph**: `hgraph sync vision-exploration --apply` exit 0, `hgraph sync observability-logs --apply` exit 0 (cả hai in cảnh báo thông tin "file không còn dính graph" nhưng `init.sql` và `test_observability_compose.py` vẫn có trong `files:` của `observability-logs`; `models.py` và 3 file khác của `vision-exploration` được hgraph báo là không còn quan hệ import nên sync bỏ khỏi bảng tự sinh). `hgraph check` (không pipe, không `--changed`):
```
hgraph check — 11 graph, 767 file source
✔ Không có vấn đề.      exit 0
```
Không tạo file mới ngoài `reports/`; không cần `hgraph add/rm`. Các graph khác không nhắc file bị xoá (grep `loki|grafana` trong `docs/graphs/*.md`: 0).

**Grep AC8** (lệnh nguyên văn trong `grep-and-allowlist.md`), kết quả sau khi sửa:
```
./.env
./benchmark/vision/codex/mongchiton-regression-20261101.json
./docs/adr/016-vision-button-scope.md
./docs/adr/017-vision-anonymous-button-bindings.md
./docs/adr/051-log-design.md
./docs/adr/052-clickhouse-log-store.md
./observability/clickhouse/init.sql
./tests/test_clickhouse_log_reader.py
./tests/test_observability_compose.py
```
Trong danh sách cho phép (`grep-and-allowlist.md`): ADR 016, 017, 051, 052, file benchmark lịch sử, `tests/test_observability_compose.py` (test chặn, tên service bị cấm), `.env` (3 khoá `GRAFANA_*`, chờ user dọn tay). Ngoài danh sách của plan: `observability/clickhouse/init.sql:32` và `tests/test_clickhouse_log_reader.py:284`, mỗi file một chú thích nhắc Loki; hai file nằm ngoài "File liên quan" nên tôi không sửa (xem ASK_PM).

## Việc còn mở cho phiên chính

1. Bước 7 (volume, image) và bước 8 (dựng lại fluent-bit, QA cuối): `reports/phase-06/ops-todo.md`. Fluent-bit đang chạy cấu hình cũ có output Loki cho tới khi dựng lại (cấu hình nằm trong image, build từ `observability/fluent-bit`).
2. `.env` thật: 3 khoá `GRAFANA_*` (không sửa, không in giá trị).
3. ASK_PM dưới đây.

ASK_PM
- question: Có cho sửa hai dòng chú thích nhắc Loki ngoài "File liên quan" (`observability/clickhouse/init.sql:32`, `tests/test_clickhouse_log_reader.py:284`) để AC8 chỉ còn đúng danh sách của plan, hay thêm hai file này vào danh sách cho phép?
  context: `reports/phase-06/grep-and-allowlist.md` (bảng "Hai file nằm ngoài"). Sửa `init.sql` chỉ đổi chú thích, không đổi DDL; `hgraph check` không bị ảnh hưởng.
  blocked_on: AC8 chỉ còn file cho phép (không chặn bước 7, 8).

## Không làm / chưa kiểm

- Không rebuild/restart container nào, không chạm `docker volume`/`image`, không chạy QA trình duyệt hay bộ Playwright `vision-dashboard.spec.ts` (phiên chính).
- Không chạy cả bộ pytest; nhóm impact xem bảng. Phase 6 không sửa mã Python sản phẩm nên hồi quy chỉ có ý nghĩa xác nhận.
- Nợ phase 2 chuyển sang QA cuối: thử chạm trần buffer 256 MiB.
- Không commit.

GRAPH_UPDATE
- graph đã cập nhật: vision-exploration, observability-logs (`sync --apply`, thêm `docs/graphs/README.md` do hgraph sinh)
- file mới đã đưa vào graph: không có (không tạo file mã/test mới; chỉ file `reports/`)
- hgraph check: `hgraph check — 11 graph, 767 file source` / `✔ Không có vấn đề.` / exit 0 (không `--changed`)
