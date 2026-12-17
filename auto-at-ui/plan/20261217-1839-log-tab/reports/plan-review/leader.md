STATUS: DONE

# Review kế hoạch log-tab (chỉ đọc; không sửa plan, không sửa code; không chạy pytest/npm/docker)

Đã đọc: AGENTS.md, plan.md, phase-01..06, survey (clickhouse.md đầy đủ, user-decisions.md), impact.html (bản text), và đối chiếu với repo thật bằng Read/Grep/git/hgraph --help. Bằng chứng lệnh ở cuối.

VERDICT: PLAN CẦN SỬA 4 CHỖ TRƯỚC KHI COOK (B1-B4). Phần còn lại là sửa chữ / bổ sung.

## 1. BLOCKING (sai thật nếu cook đúng như plan)

B1. phase-02 `fluent-bit.conf`: `[FILTER] nest` với `Match docker.*` làm hỏng output Loki chạy song song.
- Filter áp lên record dùng chung cho mọi output cùng tag. Sau `nest ... Nest_under body`, record chỉ còn `{body:{...}}`. Output Loki hiện có (`observability/fluent-bit/fluent-bit.conf:37-45`) dùng `Labels service=$service,environment=$environment,level=$level` và `remove_keys timestamp,service,environment,level`: các `$service...` không còn ở cấp 1 → mất label / dòng Loki thành `{"body":{...}}`.
- Plan khẳng định "cùng record đi tiếp tới output Loki như cũ" (phase-02 mục Luồng dữ liệu) và tiêu chí "Loki vẫn nhận log như cũ" — sai. Survey chỉ thử fluent-bit với MỘT output http (clickhouse.md mục 1), chưa bao giờ với Loki cùng lúc. Test compose (assert text của conf) không bắt được lỗi này.
- Hướng sửa (chọn trước khi cook, cả hai chưa được thử): (a) bỏ filter nest, đổi URI thành `INSERT INTO logs.app_logs (body) FORMAT JSONAsString` (ClickHouse gán cả object JSON vào cột String duy nhất, các cột còn lại là DEFAULT/MATERIALIZED đúng như DDL ở mục 3.1) — bỏ được cả filter lẫn rủi ro; hoặc (b) `rewrite_tag` sinh bản sao tag `ch.*` rồi nest chỉ trên `ch.*`, output http `Match ch.*`. Thêm một bước thử fluent-bit thật với cả hai output (đếm cả Loki lẫn ClickHouse) vào QA phase 2.

B2. phase-05 và phase-06 sửa file nằm trong manifest băm của benchmark nhưng plan không biết:
- `benchmark/vision/codex/manifest.json:31` băm `workers/playwright/src/vision-dashboard.spec.ts`; `:70` băm `workers/playwright/src/vision-observability.spec.ts`. `tests/test_codex_bridge_benchmark.py:40` (`test_offline_manifest_provenance_and_explicit_live_boundary`) so sha256 từng file. Tôi tính lại bằng python: hiện cả hai băm KHỚP (True/True) → sau phase-05 (thêm case vào vision-dashboard.spec.ts) và phase-06 (đổi tên test trong vision-observability.spec.ts) test này sẽ đỏ.
- `benchmark/vision/codex/manifest.json` không có trong danh sách file của phase nào (ngoài phạm vi, và là bước thiếu: restamp). Cần thêm vào phase-05 và phase-06: sửa spec xong thì restamp manifest (có tiền lệ: commit b372abc "restamp the Codex benchmark manifest"), và thêm `tests/test_codex_bridge_benchmark.py` vào danh sách pytest của hai phase. Tính băm bằng `read_text` (chuẩn hoá CRLF), không dùng `sha256sum` thô (cho kết quả khác).

B3. phase-06 bước 6 chạy sai thứ tự: `docker compose rm -sf loki grafana` sau khi bước 2 đã xoá hai service khỏi compose.
- `docker compose rm <service>` kiểm tên service trong cấu hình đang nạp; service đã xoá → lỗi "no such service" (tôi không chạy docker để xác nhận; đây là hành vi đã biết của compose). Ngoài ra lệnh thiếu các `-f` overlay (docker-compose.codex.yml, agent-loop, spool-volume) và `--profile claude`, đã ghi ở plan.md "Ghi chú môi trường".
- Sửa: dừng và xoá container trước khi sửa compose (hoặc `docker rm -f auto-at-ui-loki-1 auto-at-ui-grafana-1` / `up -d --remove-orphans` với đủ `-f`). Tên volume `auto-at-ui_loki-data`, `auto-at-ui_grafana-data` và image `auto-at-loki:local`, `auto-at-grafana:local` khớp compose (`docker-compose.yml:289-345`, không có `name:`), nên giữ.

B4. phase-02 compose thiếu env cho chính service `clickhouse` và thiếu giá trị mặc định.
- `users.xml` nạp mật khẩu bằng `from_env` cho CẢ HAI user (`CLICKHOUSE_WRITER_PASSWORD`, `CLICKHOUSE_READER_PASSWORD`) → service `clickhouse` phải có `environment:` cả hai. Mục "Sửa docker-compose.yml" chỉ liệt kê env cho fluent-bit (writer) và control-plane (reader), không cho `clickhouse`. Thiếu → server không khởi động (healthcheck không qua, fluent-bit `depends_on: service_healthy` chặn luôn cả đường Loki).
- `.env` thật có ở gốc repo (grep thấy `./.env` chứa Loki/Grafana) và không có hai biến mới. Compose phải dùng `${CLICKHOUSE_WRITER_PASSWORD:-<mặc định dev>}` như khối Grafana (`docker-compose.yml:327`), không chỉ ghi mặc định trong `.env.example`; plan chưa nói.
- Câu "control-plane: ... volumes `clickhouse-data`, `clickhouse-logs`" đọc như control-plane mount volume; ý đúng là khối `volumes:` cấp cao. Sửa chữ.

## 2. NÊN SỬA (mâu thuẫn / thiếu bước / sai số; không chặn nhưng sẽ gây làm lại)

Mâu thuẫn giữa phase
- P1 đếm sai: phase-01 nói "11 giá trị chưa có câu chữ" nhưng liệt kê 9 mã + 4 chuỗi tự do = 13. Kiểm `vision-provider-model.ts:73-134`: cả 9 mã đều chưa có trong `failureMessages`. Số 41 (AC7) giữ nguyên; sửa 11 → 13.
- P1 phạm vi hiển thị: `failureMessages` còn được dùng ở `vision-live-screen.tsx:87` (`latest.outcome_code`), `vision-provider-model.ts:155` (`blockedReasonMessage`), `vision-dashboard.tsx:39` (`error.code`), `vision-progress-timeline-model.ts:105` (`visionFailureLine`), `vision-result-summary.tsx:30` / `vision-task-assessment-model.ts:55` (`completionNote`). Thêm câu kiểu "Exploration stopped..." cho `observed`, `settle_timeout`, `operation_unavailable` sẽ hiện luôn ở các ngữ cảnh khác (`observed` là trạng thái cạnh ở `application/vision_events.py:250`, không phải lý do hỏng). Và hàm "mã lạ → mã đã định dạng" chỉ thay `vision-live-screen.tsx:65`; `visionFailureLine` và `completionNote` vẫn trả `undefined` cho mã lạ nên báo cáo/timeline vẫn không hiện gì, trong khi AC7 nói "hiện trên trang phiên". Phase-05 lại cấm đụng `vision-progress-timeline*`. Cần chốt: hoặc đặt fallback ở đường chung (đổi hành vi mọi nơi, cần test), hoặc nói rõ chỉ live-screen.
- P1 không cảnh báo cây bẩn cho `vision-live-screen.tsx` (git `M`, +40 dòng); chỉ plan.md nói chung. Số dòng `:65` đúng theo bản đang bẩn.
- P3 ↔ P4/P5 tên và mã lỗi: khớp (route `vision_logs.py`, `LogPage` đủ 7 trường, `detail.code`, `min_level` → `minLevel`; `apiRequest` đã đọc sẵn `ControlPlaneError.code`, `api-client.ts:16-27`). Lệch nhỏ: backend định nghĩa 3 lỗi miền (`LogStoreUnavailable/Timeout/QueryTooHeavy`) nhưng bảng ánh xạ có 5 mã 503/504 (`log_store_misconfigured`, `log_store_unconfigured` chưa có lớp lỗi); phase-04 `logErrorMessage` không có câu cho 2 mã đó (rơi vào "mã lạ") và xử lý 403 trong khi route không bao giờ trả 403 (403 của ClickHouse → 503).
- Phase-05 "Progress vẫn mount": đúng kỹ thuật (Radix TabsContent đặt `hidden={!present}`, forceMount làm present=true nên cần class ẩn); không phải lỗi.
- Ngoại lệ "một file một phase": ngoài 5 file đã ghi, còn `docs/graphs/vision-dashboard.md` (P4 và P5), `docs/graphs/vision-exploration.md` (P3 và P6), `docs/graphs/observability-logs.md` (P3 tạo, P6 sync), `docs/graphs/README.md` (hgraph tự sinh, đang `M`), và `benchmark/vision/codex/manifest.json` (B2). Chạy tuần tự nên không đạp nhau; ghi vào ngoại lệ.
- P3 cần `.env.example` cho `CLICKHOUSE_TIMEOUT_SECONDS`, `LOG_MAX_LINES`, `LOG_RETENTION_DAYS` (biến công khai mới) nhưng `.env.example` chỉ thuộc P2/P6 → P2 ghi sẵn, hoặc P3 bỏ các biến đó (xem yagni).

Bước thiếu / không chạy được như viết
- P3 QA "phiên >1 000 dòng bằng bảng thử": reader cố định `logs.app_logs`, không có cấu hình tên bảng/DB → không thử được trừ khi ghi vào bảng thật. Dùng unit test MockTransport, hoặc DB phụ cấu hình được ở QA.
- P3 SQL mẫu `ORDER BY ts LIMIT 1001` (ASC) mâu thuẫn "lần đầu lấy dòng mới nhất (sắp ngược rồi đảo)"; thiếu bản DESC và điều kiện `min_level`. `after` không nói `>` hay `>=` (ts mức ms nên `>` làm rơi dòng cùng ms; nên `>=` + khử trùng theo `id`). Khi dùng `after` mà vẫn >limit dòng thì `truncated` làm mất khoảng giữa.
- P3 "id ổn định: ts ns + băm": cột `ts` là `DateTime64(3)` (ms), không có ns. Chỉ cần băm `ts+body`.
- P3 `end − start ≤ 24 h` không nói cắt đầu nào khi vượt (phiên `running` zombie > 24 giờ); phải giữ phần mới nhất.
- P3 giới hạn phản hồi 2 MB: không có mã lỗi cho trường hợp vượt. Dòng tới 32 KB (`Skip_Long_Lines`), 1 001 dòng có thể vượt 2 MB hợp lệ.
- P3 tham số thời gian: `DateTime64(3)` không múi giờ lấy múi giờ server, định dạng phải là `YYYY-MM-DD hh:mm:ss.fff` (không phải ISO có `T/Z`). Khai `DateTime64(3,'UTC')` và ghi format vào plan.
- P3 phụ thuộc: kiểm quyền + lấy `operation_id` + `job_id` cần hai repository khác nhau (`SqlAlchemyVisionRepository`, `repositories.py:1453`; `SqlAlchemyCodexBridgeJobRepository`, `infrastructure/persistence/codex_bridge_repository.py:24`); plan không nói `SessionLogs` nhận cả hai ra sao trong transaction ngắn (xem shrink). Đường dẫn của `codex_bridge_repository.py` nên ghi đủ.
- P5 không có lệnh chạy spec Playwright (chỉ "chạy bằng harness, port 3108"); đưa lệnh cụ thể. Link "View session log" chỉ hiện với phiên v4 (plan chỉ nói tab).
- P5 AC "tối đa 4 request/phút": mở tab gọi ngay (t=0) rồi 15, 30, 45 = 4 lần trong [0,60), lần thứ 5 ở t=60; QA đếm cửa sổ 60 s có thể ra 5. Ghi rõ cách đếm.
- P2 an ninh: chưa có bước kiểm user `default` của image không đăng nhập được từ container khác (survey mục 8.5: chưa chặn `networks`). Thêm vào QA: từ container khác gọi `http://clickhouse:8123/?query=SELECT 1` không auth phải bị từ chối.
- P2 "bỏ chunk sau khoảng 10 phút": với `scheduler.base 5`, `cap 60`, `Retry_Limit 10`, mỗi lần chờ ngẫu nhiên trong [5, min(60, 5·2^n)], tổng điển hình khoảng 4 phút, tối đa 10 phút (tự tính từ công thức survey trích, chưa chạy). QA "5 phút" có thể rơi giữa; kỳ vọng ghi là 4-10 phút.
- P6 grep AC loại `qa-test/`: thư mục này không tồn tại (có `qa/`). Grep thật còn ra `.env`, `benchmark/vision/codex/mongchiton-regression-20261101.json`, `.next/`, `.pytest_cache/`: thêm vào danh sách loại. `.env` cục bộ (không vào git) còn `GRAFANA_*` → ghi bước dọn tay, hỏi user (file nhạy cảm, agent không sửa).
- P6 file-liệt-kê dòng `docs/graphs/vision-exploration.md, observability-logs.md — hgraph sync --apply` thiếu slug (cú pháp `sync [slug|--all]`); mục "Graph liên quan" của chính phase viết đúng `hgraph sync <graph> --apply`.
- P6 `docs/operations.md` còn nhắc Grafana ở `:19` (ngoài `:3,5,7,27`); bước grep sẽ bắt, chỉ cần sửa danh sách.
- hgraph có hỗ trợ file cấu hình (`.conf`, `.xml`, `.sql`) hay không chưa rõ: `hgraph which` báo `fluent-bit.conf` và `docker-compose.yml` "chưa thuộc graph nào". P3 giả định `hgraph new observability-logs` phủ được; thử sớm ở P2 (không cần mã).

Số dòng trích dẫn đã kiểm (khoảng 30 chỗ)
- Đúng: `vision-provider-model.ts:73-134,136,155`; `vision-live-screen.tsx:65`; `runs/[id]/page.tsx:94`; `run-api.ts:11`; `vision-session-detail.tsx:100,104-113,110,26-28` (completionReason ở :29-30); `vision-result-summary.tsx:30`; `vision-progress-timeline-model.ts:54`; `vision-operation-model.ts:34`; `repositories.py:1459`; `models.py:198,360`; `config.py:139,168`; `ports.py:248`; `vision_screen.py:20`; `agent_task_consistency.py:70`; `main.py:98-110`; `pyproject.toml:13` (httpx); `routes/vision.py` 1 176 dòng, mẫu `get_consistency` :934-955; `.env.example:145-148`; `test_observability_compose.py:27-61,43,104,131-137`; `redact.lua:4`; `README.md:307,313-314`; `docs/operations.md:3,5,7,27`; spec `:335,412,627` (click "Technical details"; "Advisory session progress" thực ở :628, :813); ruff E501 tại `benchmark/vision/accuracy/run.py:292` (đã chạy, đúng 1 lỗi).
- SAI: `vision_worker.py:60` → `class HttpVisualWorker` ở :69. `dependencies/vision.py:63` (`vision_screen`) → :72; `:79-100` (`vision_screen_stream`) → :87-108. `checklists/[id]/page.tsx:312` "timer + visibilitychange" → không có listener `visibilitychange` nào trong dashboard; trang dùng `setInterval` + kiểm `document.visibilityState` (:313-320). phase-04 "mẫu hàm `get`/`getJson`" → không tồn tại; mẫu thật là `apiRequest`. phase-04 "16 file import generation-api" → 12 file. phase-05 "Radix 1.2.1" → `radix-ui` 1.8.1. phase-06 "observability/loki/ ... gồm cả Dockerfile đang bẩn" → chỉ `loki-config.yaml` bẩn; `Dockerfile` sạch. Xoá file đang bẩn làm mất bản chưa commit vĩnh viễn: ghi vào bước hỏi user trước khi xoá.
- Đường dẫn: mọi file "Sửa" đều tồn tại; file "Tạo" chưa có (đúng); `docs/adr/052` chưa có, 051 là số lớn nhất (đúng); `plan/20261213-1039-log-redesign/reports/phase-05/` tồn tại.
- Lệnh: `hgraph brief/add/new/sync/check` đúng cú pháp (`hgraph --help`; `new` cần `--feature` và `--entry`). `CODEX_BRIDGE_ENABLED=false uv run pytest ... --basetemp ... -p no:cacheprovider`, `docker compose ... up -d --build <svc>`, `docker compose exec clickhouse clickhouse-client -q "..."`, `npm test` / `tsc --noEmit` / `eslint .` (package.json: `node --experimental-strip-types --test`) đúng. Lệnh sai duy nhất: B3.

## 3. Cây bẩn (git status, 201 mục) và phase dễ đạp lên

Đã `M` và sẽ bị sửa chồng: P1 `vision-live-screen.tsx` (+40); P2 `fluent-bit.conf`, `docker-compose.yml`, `.env.example`, `tests/test_observability_compose.py`; P3 `config.py` (+27), `api/v1/router.py` (+10), `repositories.py` (74 dòng), `docs/graphs/vision-exploration.md`; P4 `generation-api.ts`, `docs/graphs/vision-dashboard.md`; P5 `vision-session-detail.tsx`, graph vision-dashboard; P6 `README.md`, `observability/loki/loki-config.yaml` (sẽ bị xoá), `vision-observability.spec.ts`; `docs/adr/051-log-design.md` đang chưa theo dõi (`??`) nên "thêm một dòng đầu" nằm trong file chưa commit. Sạch (không rủi ro đạp): `ports.py`, `dependencies/vision.py`, `codex_bridge_repository.py`, `generation-types.ts`, `vision-dashboard.spec.ts`, `docs/operations.md`, `vision-agent-operations.md`, `codex-local-bridge.md`, `redact.lua`, `loki/Dockerfile`.
- Nguy hiểm nhất: P2 (4 file dày thay đổi của plan log-redesign, gồm fluent-bit.conf) và P6 (cùng 4 file + README). Plan đã dặn đọc `git diff`; nên nâng "user commit plan log-redesign trước khi cook" (plan.md mục 6) thành điều kiện cứng. Lưu ý commit đó là 201 mục lẫn nhiều plan khác: hỏi user phạm vi.
- P1 và P5 đụng cùng cụm component nhưng khác file; không đạp nhau.

## 4. Tính khả thi P2, P3 so với survey

Đã chứng minh trong survey (tin được): `output http` → `INSERT ... JSONEachRow` (gzip, basic auth, 1 302/1 302 dòng, trung vị 590 ms, outage 30 s không mất/trùng 6 800/6 800); DDL `MATERIALIZED` + `PARTITION BY toDate(ts)` + `TTL` + `ttl_only_drop_parts` + bloom filter; user `readonly=1` với `param_xxx` và mã lỗi 158/160/241/396/497/516; `from_env`; healthcheck wget; cấu hình lowmem; `ALTER ADD COLUMN MATERIALIZED` 0,2 s.
Chưa chứng minh (plan đã thừa nhận phần lớn): tham số `Array(String)` qua HTTP (plan có phương án POST và dừng hỏi user; thêm phương án multipart form cho `param_ops` nếu URL dài); `scheduler.cap 60` + `Retry_Limit 10` (`scheduler.cap` là khoá `[SERVICE]` có từ fluent-bit 1.8.7 theo tài liệu nhánh master mà survey trích, nên hợp lệ ở 4.2.0, nhưng hành vi bỏ chunk chưa chạy; QA phase 2 có đo); `storage.total_limit_size 256M` (đã thử 64M, chưa chạm trần); `kiri_raw` + `container.log` thật (QA phase 2 đặt FAIL nếu hỏng, tốt); `<logger><level>warning</level>`; `max_execution_time=4` (survey thử 5).
Chưa ai thử: fluent-bit với HAI output cùng lúc (B1). Điểm nhỏ để QA xác nhận: `default_format=JSONEachRow` trên URL với user `readonly=1` (survey 2.4 dùng trong truy vấn đã chạy nhưng không nêu rõ user nào; nếu bị READONLY 164 thì ghi `FORMAT JSONEachRow` trong câu lệnh); mục tiêu 8 giây (httpx timeout theo từng giai đoạn; bọc `asyncio.timeout` nếu muốn bảo đảm cứng AC5).

## 5. Over-engineering (ponytail-review, mỗi dòng một phát hiện)

- native: phase-02 `fluent-bit.conf` `[FILTER] nest` → dùng `FORMAT JSONAsString` trong URI INSERT, bỏ filter (đồng thời sửa B1; chưa thử, cần thử trước).
- native: phase-02 `docker-compose.yml` volume `clickhouse-logs` + mount `/var/log/clickhouse-server` → cấu hình logger chỉ ra console (`config.xml` gỡ `<log>`/`<errorlog>` bằng `remove="1"`, giữ console) để log vào json-file đã có; bỏ một volume và một mount (cần kiểm image 26.8.51 mặc định ghi đâu).
- yagni: phase-02 `init.sql` bloom_filter cho `run_id`, `correlation_id` → không truy vấn nào của plan lọc theo hai cột này, 30 ngày chỉ ~100 nghìn dòng (~10-20 MB, survey mục 2.3); giữ index `session_id`, `operation_id`, `job_id`; cột giữ cho người vận hành.
- yagni: phase-03 `config.py` `log_max_lines`, `log_retention_days`, `clickhouse_timeout_seconds` (+ ge/le) → hằng số trong `domain/log_lines.py`; chỉ `clickhouse_url`, `clickhouse_reader_user`, `clickhouse_reader_password` cần env. Giảm đụng `config.py` (195 file phụ thuộc), bỏ biến công khai không tài liệu; `log_retention_days` còn trùng TTL trong `init.sql` (hai nguồn sự thật).
- shrink: phase-03 hai hàm repo ở hai file → một hàm `log_scope_ids(tenant_id, session_id)` trên `SqlAlchemyVisionRepository` trả `(operation_ids, job_ids)`; bỏ sửa `codex_bridge_repository.py` và bỏ dựng repository thứ hai ở dependency.
- yagni: phase-03/04 `returned`, `window{from,to}`, `retention_hours` trong phản hồi: P4/P5 không dùng (`emptyReason` ghi cứng "30 days") → bỏ, hoặc dùng `retention_hours` thay chuỗi cứng. ĐÃ DUYỆT trong artifact (impact.html dòng 95): chỉ đánh dấu cho user quyết, không cắt.
- shrink: phase-03/04 `after` + `mergeLines` (khử trùng, trần N, cờ cắt) + `id` băm ổn định → làm mới = gọi lại lấy `limit` dòng mới nhất rồi thay toàn bộ danh sách (500 dòng/15 giây là nhỏ); bỏ `after`, merge, lỗi mất khoảng giữa khi `truncated`. ĐÃ DUYỆT (impact.html 90, 92, 122): để user quyết.
- delete: phase-04 test `generation-api.test.ts` "phản hồi sai kiểu bị từ chối" → `apiRequest` không kiểm kiểu; thêm validator runtime chỉ cho test này là thừa (ép kiểu tĩnh như các hàm lân cận).
- stdlib: phase-04 `linesAsNdjson` → `lines.map((l) => JSON.stringify(l)).join("\n")` ngay tại nút Copy, không cần hàm model riêng. Nút Copy nằm trong phạm vi duyệt nhưng impact.html 187 ghi "không bắt buộc": để user quyết.
- yagni: phase-03 cắt `fields` 200 ký tự / tối đa 20 khoá (cộng allowlist, `message` 300, 2 MB) → giữ allowlist và `message` 300; bỏ cắt theo độ dài chuỗi `fields` và số khoá (allowlist đã giới hạn khoá).
- Giữ nguyên (user yêu cầu, không đề nghị cắt): tab Log, ClickHouse, nguyên nhân hỏng từ DB, gỡ Loki+Grafana, giữ fluent-bit. `non_replicated_deduplication_window` đã cắt khỏi phase 2 (đúng artifact mục L). "Warnings and errors only" và "Copy NDJSON": plan.md đã ghi chưa có yêu cầu cắt, để user quyết.

## CONVENTION_ISSUE / CONVENTION_CHANGE
- Không có khối CONVENTION_CHANGE. Ghi nhận `docs/api-conventions.md` không tồn tại (plan đã tự nêu ở phase-03): mã lỗi 503/504 là đề xuất của plan, không có chuẩn để đối chiếu.

## EVIDENCE (lệnh đã chạy)
- `git status --short | wc -l` → 201; `git status --short -- <các file phase sửa>` (danh sách bẩn ở mục 3).
- `hgraph --help` (cú pháp add/new/sync/check/brief đúng); `hgraph which observability/fluent-bit/fluent-bit.conf docker-compose.yml apps/control-plane/config.py` → hai file đầu "chưa thuộc graph nào", config.py thuộc 4 graph.
- `uv run ruff check benchmark/vision/accuracy/run.py` → `E501 ... run.py:292:101 ... Found 1 error` (khớp AC9). Không chạy ruff toàn repo, pytest, npm, docker.
- python: băm sha256 (`read_text` + encode) của `vision-dashboard.spec.ts` và `vision-observability.spec.ts` so với `benchmark/vision/codex/manifest.json` → True, True (B2).
- `grep -rIl -i -E "loki|grafana" ...` (loại node_modules, .git, .venv, .pytest-artifacts, plan) → danh sách file ở mục 2 (P6), gồm `.env`, `benchmark/vision/codex/mongchiton-regression-20261101.json`, `.next/`, `.pytest_cache/`.
- Đọc trực tiếp các file nguồn đã trích (Read/sed/grep); không mở tiến trình hay container nào.
