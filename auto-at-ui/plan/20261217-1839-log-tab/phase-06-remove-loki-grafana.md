---
phase: 6
title: "Gỡ Loki và Grafana, tài liệu, hồi quy"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [1, 2, 3, 4, 5]
---

## Mục tiêu

Sau khi user đã thử tab Log và đồng ý: gỡ Loki và Grafana khỏi compose, fluent-bit chỉ còn output ClickHouse, tài liệu và test phản ánh đích log mới, ADR-052 chốt, QA cuối phủ toàn bộ tiêu chí và hồi quy.

**Điều kiện vào phase (điểm dừng):** user xác nhận bằng lời đã thử tab Log trên stack local và đồng ý gỡ. Chưa có thì không bắt đầu. Ghi lời xác nhận vào `reports/phase-06/user-go.md`.

## Database Impact

- Postgres: không đụng.
- ClickHouse: không đổi.
- Loki và Grafana: dữ liệu cũ mất hết, không di trú (đã duyệt). Xoá volume không hoàn tác.

## File liên quan

Xoá:
- `observability/loki/` (gồm `Dockerfile`, `loki-config.yaml`) — kiểm `git ls-files observability/loki` trước để biết đủ file. Chỉ `loki-config.yaml` đang bẩn (thay đổi chưa commit của plan trước); xoá nó làm mất bản chưa commit vĩnh viễn: hỏi user ở điểm dừng trước khi xoá.
- `observability/grafana/` (provisioning datasource, dashboard `run-investigation.json`, `Dockerfile`).

Sửa (cây bẩn: đọc `git diff` từng file trước khi sửa chồng):
- `observability/fluent-bit/fluent-bit.conf` — bỏ output Loki, chỉ giữ ClickHouse; kiểm không còn tham chiếu `loki`.
- `observability/fluent-bit/redact.lua` — chỉ chữ trong comment (`:4` "proceed to Loki"); logic giữ nguyên. Test đang assert chuỗi này (`test_observability_compose.py:43`) nên đổi cùng lúc.
- `docker-compose.yml` — xoá khối `loki`, `grafana`; volume `loki-data`, `grafana-data`; `depends_on`/env của fluent-bit trỏ Loki; mọi `GRAFANA_*`.
- `.env.example` — xoá khối Grafana. `.env` thật (không vào git) còn `GRAFANA_*`: agent không sửa; ghi bước dọn tay và hỏi user.
- `tests/test_observability_compose.py` — viết lại các assert Loki/Grafana (`:27-61`, `:104`, `:131-137`); thêm: compose không còn service `loki`, `grafana`; fluent-bit không có output `loki`; `redact.lua` comment mới.
- `README.md` (`:307`, `:313-314`) — trỏ sang ClickHouse và tab Log; thay lệnh `docker exec loki wget` bằng `docker compose exec clickhouse clickhouse-client -q "SELECT ..."`.
- `docs/operations.md` (`:3,5,7,19,27`) — câu `:27` ("không dựng truy vấn log từ id") mâu thuẫn với tính năng mới: sửa thành "id phiên chỉ truy vấn qua route có kiểm quyền".
- `docs/vision-agent-operations.md` (`~:272-310,305,317,362,420,433,446,723`) và `docs/codex-local-bridge.md` (`:223`) — viết lại các mục Loki, Grafana.
- `docs/adr/052-<slug>.md` — chốt (accepted) với số đo QA phase 2–3; `docs/adr/051-log-design.md` chỉ thêm một dòng ở đầu: "Superseded in part by ADR-052" (phần đích Loki, Grafana). ADR-016, 017 nhắc Loki như bằng chứng lịch sử: giữ nguyên.
- `workers/playwright/src/vision-observability.spec.ts` (`:12`) — chỉ đổi tên test ("carry Loki envelope"). **Restamp** `benchmark/vision/codex/manifest.json` (`:70` băm file này; `tests/test_codex_bridge_benchmark.py:40` so sha256, băm bằng `read_text` chuẩn hoá CRLF) và chạy `tests/test_codex_bridge_benchmark.py`.
- `docs/graphs/vision-exploration.md`, `docs/graphs/observability-logs.md` (graph mới của phase 3) — `hgraph sync <slug> --apply`.

`docs/code-standards.md` và `AGENTS.md`: **không sửa** khi chưa được user duyệt; nếu có chỗ nhắc Loki/Grafana, ghi `CONVENTION_CHANGE` và hỏi.

## Luồng dữ liệu của phase này

Chỉ rút bớt: stdout → fluent-bit → ClickHouse (Loki, Grafana không còn). Tab Log đọc ClickHouse như phase 3, không đổi.

## Convention áp dụng

- `AGENTS.md` mục "Boundaries requiring user direction": xoá volume/image, đổi hạ tầng: đã hỏi user ở điểm dừng.
- `AGENTS.md` mục "Required checks before helping": `ruff`, `pytest`; test đi cùng thay đổi hành vi.
- ADR-051/052: log stdout vẫn là lớp 1.

## Graph liên quan

- Đọc trước: `docs/graphs/vision-exploration.md`, `docs/graphs/observability-logs.md`.
- Sau: `hgraph sync <graph> --apply` (file xoá), `hgraph check` và đọc exit code trực tiếp.

## Các bước thực hiện

1. Kiểm điều kiện vào (user-go). Dọn đường: `git ls-files observability/loki observability/grafana` và `grep -rIl -i -E "loki|grafana" --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=.venv --exclude-dir=.pytest-artifacts --exclude-dir=.pytest_cache --exclude-dir=.next --exclude-dir=tmp --exclude-dir=plan --exclude-dir=qa .` để có danh sách đủ chỗ nhắc; so với danh sách ở trên; ghi danh sách cho phép cuối (ADR lịch sử 016, 017, 051, 052; `benchmark/vision/codex/mongchiton-regression-20261101.json`) vào `reports/phase-06/`.
2. (Phiên chính, sau khi user đồng ý ở điểm dừng, gồm cả việc xoá `loki-config.yaml` đang bẩn) **gỡ container trước khi sửa compose**: `docker ps -a` lấy đúng tên (mặc định `auto-at-ui-loki-1`, `auto-at-ui-grafana-1`) rồi `docker rm -f <hai tên>`; `docker compose rm` sẽ lỗi "no such service" khi hai service đã bị xoá khỏi compose và thiếu các `-f` overlay. Chưa xoá volume và image ở bước này.
3. Sửa `fluent-bit.conf`, `redact.lua` (comment), compose, `.env.example`; xoá hai thư mục.
4. Sửa test compose; restamp manifest; chạy `uv run ruff check .` và pytest (xem Unit test).
5. Sửa tài liệu; chốt ADR-052; ADR-051 một dòng (file đang `??`, chưa theo dõi: dòng này nằm trong file chưa commit).
6. `docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude config -q` (kiểm hợp lệ, không dựng, không in giá trị đã giải vì có mật khẩu), exit 0.
7. **Dừng, hỏi user ngay trước lệnh không hoàn tác**, rồi (phiên chính chạy sau khi user đồng ý; `docker volume ls` trước để kiểm tên, không dùng `prune`): `docker volume rm auto-at-ui_loki-data auto-at-ui_grafana-data`, `docker image rm auto-at-loki:local auto-at-grafana:local`. Ghi từng lệnh và kết quả vào `reports/phase-06/ops.md`.
8. (Phiên chính) Dựng lại `fluent-bit`; xác nhận ClickHouse vẫn nhận log; chạy QA cuối.

## Unit test phải viết

- `tests/test_observability_compose.py` đã nêu ở trên.
- Lệnh: `uv run ruff check .` (chấp nhận đúng 1 lỗi sẵn có `benchmark/vision/accuracy/run.py:292`; lưu bản in ruff của baseline để so); `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_observability_compose.py tests/test_clickhouse_log_reader.py tests/test_session_logs.py tests/test_vision_logs_routes.py tests/test_codex_bridge_benchmark.py --basetemp=.pytest-artifacts/<mới> -p no:cacheprovider` cộng các file test trong `hgraph impact` của `config.py`, `router.py`, `repositories.py` chạy được (chia nhóm ≤ 9 phút mỗi lệnh; số test `skipped` phải bằng 0); trong `apps/dashboard`: `npm test`, `tsc`, `eslint`; bộ Playwright `vision-dashboard.spec.ts` qua harness (lệnh ở phase 5) không fail thêm so với baseline.

## Tiêu chí xong (checklist)

- [ ] `docker compose` (đủ 4 `-f` và `--profile claude`) `config -q` exit 0; không còn service hay volume `loki`, `grafana`; `GRAFANA_*` biến mất khỏi `.env.example` và compose.
- [ ] fluent-bit chỉ còn output ClickHouse; ClickHouse vẫn nhận log sau khi dựng lại.
- [ ] `grep` ở bước 1 chỉ còn các file trong danh sách cho phép (ADR lịch sử, file benchmark lịch sử); không còn chỉ dẫn mở Grafana hay truy vấn Loki.
- [ ] `observability/loki/`, `observability/grafana/` đã xoá; container, volume và image đã xoá sau khi user đồng ý; `.env` thật đã được user dọn `GRAFANA_*` hoặc ghi vì sao giữ.
- [ ] ADR-052 accepted; ADR-051 có dòng "Superseded in part".
- [ ] Mọi tiêu chí AC1–AC9 trong `plan.md` có bằng chứng; ruff, pytest liên quan, `npm test`, `tsc`, `eslint`, `hgraph check` sạch so với mốc.

QA cuối (bắt buộc, phủ toàn bộ AC và hồi quy):
- AC1, AC2, AC5: dòng mới vào bảng; dừng ClickHouse 30 giây không mất; 503 trong dưới 8 giây (các số đo có thể chép từ phase 2 và 3 nếu cấu hình không đổi, nhưng đo lại một mẫu sau khi Loki bị gỡ; mệnh đề "Loki vẫn nhận" của AC2 không còn áp dụng sau phase này, đã kiểm ở phase 2). Mọi `docker compose exec` dùng `-T`.
- AC3, AC4: ma trận tenant và danh sách trường trên stack.
- AC6, AC7: tab Log và nguyên nhân hỏng trên trình duyệt với ảnh.
- AC8: `docker compose ps` không có Loki, Grafana; `docker volume ls` không có volume của chúng; ảnh `grep` tài liệu.
- Hồi quy: trang phiên và trang run vẫn mở được; `tests/test_codex_bridge_benchmark.py` xanh; `GET /healthz`; task-ui một phiên (nếu hai phiên QA trước vẫn gặp `unavailable provider_timeout` thì ghi rõ là chưa chạy được và vì sao, không báo PASS); một phiên tạo mới có log trong tab sau dưới 10 giây.
- mongchiton.vn (production) chỉ khi user đồng ý ở lượt đó; mặc định không chạm.

## Rủi ro & tín hiệu nhận biết hỏng

- Xoá nhầm volume dữ liệu của service khác: chỉ hai volume nêu tên, kiểm `docker volume ls` trước khi xoá; không dùng `prune`.
- Gỡ Loki mà fluent-bit còn trỏ Loki: fluent-bit retry vô hạn log lỗi; tín hiệu `[error]` lặp lại; grep `loki` trong `fluent-bit.conf` trước khi dựng.
- Tài liệu còn nhắc Grafana: grep ở checklist.
- Cây bẩn: nhiều file ở trên có thay đổi chưa commit của plan log-redesign; đọc `git diff` trước, không `git checkout`/`restore` file nào.
- Xoá volume `fluent-bit-buffer` sẽ nhân đôi dòng: không động.
- ClickHouse là kho log duy nhất sau phase này: ghi trong tài liệu vận hành cách xem tay (`docker compose exec clickhouse clickhouse-client`) và rằng `docker logs` vẫn là đường dự phòng.
