STATUS: FAIL

# Leader review phase 6 (r1) — gỡ Loki và Grafana

VERDICT: FAIL (một BLOCKING nhỏ: lỗi ruff mới; mọi thứ khác đạt)
CONVENTION: `AGENTS.md`, `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md; không có `docs/api-conventions.md`). Mục "Required checks before helping" (ruff sạch ngoài lỗi sẵn có) bị lệch ở `tests/test_clickhouse_log_reader.py:284`. Không có chỗ nào nhắc Loki/Grafana trong hai file này nên không có CONVENTION_CHANGE.
GRAPH: `hgraph check` -> "11 graph, 767 file source / Không có vấn đề." exit 0 (không `--changed`). File mới đã vào graph: không có file mã mới trong phase 6 (observability-logs và vision-exploration đã sync; `grep -i loki|grafana docs/graphs/*.md` = 0).

## BLOCKING
- `tests/test_clickhouse_log_reader.py:284` — dòng chú thích do phiên chính sửa ("...(ids replaced); the old pipeline had removed three keys of each.") dài 111 ký tự > 100 -> `uv run ruff check .` giờ báo 2 lỗi (E501 ở `benchmark/vision/accuracy/run.py:292` là mốc cho phép; E501 ở file test này là MỚI). Bản gốc ("Loki had removed...") ngắn hơn 12 ký tự, nằm trong giới hạn. Tiêu chí xong yêu cầu "chấp nhận đúng 1 lỗi sẵn có". Sửa: ngắt dòng hoặc rút câu (<= 100 ký tự); chỉ là chú thích, không đổi logic.

## Kiểm theo trọng tâm
1. fluent-bit (`observability/fluent-bit/fluent-bit.conf`): chỉ còn một `[OUTPUT]` `http` tới ClickHouse (`:40-55`); `Retry_Limit 10` (`:53`), `storage.total_limit_size 256M` (`:55`), `scheduler.cap 60` (`:10`) còn; `[INPUT]`, `[FILTER] parser first_party_json`, `[FILTER] lua` không đổi; không còn chữ `loki`. `redact.lua`: diff chỉ 2 dòng comment (`:4-5`), logic không đổi.
2. `docker-compose.yml`: không còn service/volume `loki`, `grafana`, `GRAFANA_*`; `fluent-bit.depends_on` = `{clickhouse: service_healthy}` (`:318-320`). Phần còn lại của diff (service `clickhouse`, `CLICKHOUSE_*` của control-plane/fluent-bit, volume `clickhouse-data`) là của phase 2-3, không phải phase 6, đã đối chiếu và không bị phá. `docker compose` 4 `-f` + `--profile claude` (có `CLAUDE_BRIDGE_TOKEN_DIR`) `config -q`: exit 0. (Không đặt biến đó thì exit 1; đã biết từ memory, không phải lỗi của phase.)
3. Test chặn: `tests/test_observability_compose.py` `test_loki_and_grafana_are_gone_from_compose_env_and_the_tree` (4 file compose không có service/volume/depends_on `loki`, `grafana`; `GRAFANA_` không còn trong compose và `.env.example`; hai thư mục không tồn tại) + `test_fluent_bit_sends_every_record_to_clickhouse_and_nowhere_else` (`set(outputs) == {"http"}`, Retry_Limit, total_limit, scheduler.cap, không có "loki"). Assert thật, không rỗng; quay lại Loki/Grafana sẽ làm test đỏ.
4. Tài liệu: `README.md`, `docs/operations.md` (câu mâu thuẫn "không dựng truy vấn log từ id" đã thành "id phiên chỉ truy vấn qua route có kiểm quyền"), `docs/vision-agent-operations.md`, `docs/codex-local-bridge.md`: không còn hướng dẫn mở Grafana hay truy vấn Loki/LogQL; thay bằng tab Log và `docker compose exec -T clickhouse clickhouse-client`. Các cột dùng trong truy vấn (`correlation_id`, `session_id`, `run_id`, `service`, `event`, `message`, `ts`) đều có trong `observability/clickhouse/init.sql`.
5. ADR: 052 `Status: accepted (2026-12-18)`, có Context/Decision/Consequences, bảng Measurements khớp phase 2-3 (Retry/cap/256M, 987 ms/1,719 ms, 240/240, 12 phút 920/1,640, 503 trong 2,05-2,07 s dưới 8 s, 194 passed). ADR-051 chỉ thêm đúng một dòng "Superseded in part by ADR-052" (`docs/adr/051-log-design.md:3`), nội dung khác không đổi.
6. Manifest: `benchmark/vision/codex/manifest.json` diff 3 dòng băm (`vision-dashboard.spec.ts`, `vision-observability.spec.ts`, `domain/ports.py`). Chỉ `vision-observability.spec.ts` là của phase 6; hai dòng kia do thay đổi chưa commit của phase 3-5 (dashboard spec, ports.py); `tests/test_codex_bridge_benchmark.py` xanh nên các băm khớp nguồn hiện tại. Không có băm thừa.
7. Thư mục `observability/loki`, `observability/grafana` đã xoá (`ls observability` = `clickhouse`, `fluent-bit`); `git status` hiện 6 file `D`. `init.sql:32` và `test_clickhouse_log_reader.py:284` chỉ đổi chú thích (DDL/logic không đổi; `init.sql` còn trong `??` nên khớp với test TTL 30 DAY).
8. Scope: file đổi đều nằm trong "File liên quan" cộng hai dòng chú thích phiên chính đã nêu. `docs/graphs/README.md` do hgraph tự sinh.

## Grep loại trừ (lệnh trong prompt)
```
./benchmark/vision/codex/mongchiton-regression-20261101.json
./docs/adr/016-vision-button-scope.md
./docs/adr/017-vision-anonymous-button-bindings.md
./docs/adr/051-log-design.md
./docs/adr/052-clickhouse-log-store.md
./tests/test_observability_compose.py
```
Đúng danh sách kỳ vọng, không có file khác (`init.sql`, `test_clickhouse_log_reader.py`, `.env` đã sạch).

## Over-engineering (ponytail-review)
- Không có `delete:` / `yagni:` / `stdlib:` / `native:`, không có dependency mới (`xml.etree.ElementTree` là stdlib, trong test).
- `tests/test_observability_compose.py:27-45`: shrink: `_fluent_sections` + `_env_default` tự viết parser; chấp nhận được (thay đổi thuộc phase 2 là chính, test cần so từng khoá của một `[OUTPUT]`). Không chặn.

## OPTIONAL (không chặn)
- `docs/adr/052-clickhouse-log-store.md` mục "Left to the operator": còn nói volume/image "are not deleted by the repository ... removed by hand after the user's separate answer"; nay đã xoá (`ops.md`). Có thể đổi thành quá khứ. Dòng tham chiếu `reports/phase-06/ops-todo.md` (file thực tế là `ops.md`/`ops-todo.md` tuỳ có tồn tại).
- Developer ghi "Impact 4" chưa có dòng tổng (bị cắt timeout); phase 6 không sửa mã Python sản phẩm nên rủi ro thấp, nhưng nhóm này vẫn là "chưa chạy xong". Không chặn phase 6; phiên chính nên nêu trong báo cáo QA cuối.

## EVIDENCE
- `grep -rIl -i -E "loki|grafana" ...` -> 6 file ở trên, exit 0.
- `hgraph check` -> `hgraph check — 11 graph, 767 file source` / `✔ Không có vấn đề.` / `hgraph exit 0`.
- `uv run ruff check . --output-format concise`:
  `benchmark\vision\accuracy\run.py:292:101: E501 Line too long (104 > 100)` (mốc)
  `tests\test_clickhouse_log_reader.py:284:101: E501 Line too long (111 > 100)` (MỚI) / `Found 2 errors.`
- `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/leader-p6 -p no:cacheprovider tests/test_observability_compose.py tests/test_clickhouse_log_reader.py tests/test_codex_bridge_benchmark.py -q -rs` -> `91 passed, 3 skipped in 3.10s` (3 skip = `test_codex_bridge_benchmark.py:59`, `:145` x2, "run in offline harness image", đã biết; không cần Postgres).
- `docker compose` 4 `-f` + `--profile claude` + `CLAUDE_BRIDGE_TOKEN_DIR` đặt `config -q` -> exit 0.
- Không dùng docker ngoài `config -q`, không chạy Playwright.
