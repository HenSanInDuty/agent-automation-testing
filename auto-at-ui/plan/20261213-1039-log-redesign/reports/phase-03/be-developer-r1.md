STATUS: DONE

# Phase 3 (B1): ong thu log toi Loki — be-developer r1

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (chi la chi muc tro ve AGENTS.md), plan.md tieu chi 3-4 va 10, phase-03-log-pipeline.md
- graphs: khong graph nao phu observability/** va cac file compose (hgraph brief: "Khong graph nao phu"). De xuat: neu muon, mot graph `observability` sau khi phase 3-7 xong; khong lam o phase nay.
- blast radius: 0 file bi phu thuoc / 0 file phu thuoc (hgraph brief; cac file la cau hinh, khong co import)

## Impact inventory

Database: khong dung.

File sua (khong tao file moi, khong xoa):
- `observability/fluent-bit/fluent-bit.conf` — `[INPUT] Path /var/lib/docker/containers/${CONTAINER_LOG_GLOB}`, `Parser ${CONTAINER_LOG_PARSER}`. Giu `Read_from_Head On`, `Refresh_Interval 5`, `DB /buffers/tail.db`, `Labels`.
- `observability/fluent-bit/parsers.conf` — them parser `kiri_raw` (duoc phep: dinh dang log Kiri khac Docker). Parser `docker` va `first_party_json` giu nguyen.
- `observability/loki/loki-config.yaml` — `server.log_level: warn`. `retention_period` khong doi (720h).
- `docker-compose.yml` — anchor `x-logging` (json-file, max-size 10m, max-file 3) gan cho tat ca 16 service; fluent-bit: mount `${CONTAINER_LOG_DIR:-/var/lib/docker/containers}:/var/lib/docker/containers:ro` + env `CONTAINER_LOG_GLOB` (mac dinh `*/*-json.log`) va `CONTAINER_LOG_PARSER` (mac dinh `docker`); temporal: `LOG_LEVEL: warn`.
- `docker-compose.codex.yml` (da co thay doi chua commit, sua chong len) — anchor `x-logging` rieng + `logging` cho `codex-bridge`, `claude-bridge`.
- `docker-compose.agent-loop.yml` — anchor rieng + `logging` cho `task-target`.
- `docker-compose.spool-volume.yml` — anchor rieng + `logging` cho `spool-init`.
- `docker-compose.dev.yml` — khong sua (chi ghi de command/volume cua control-plane, khong lien quan).
- `.env.example` — `CONTAINER_LOG_DIR`, `CONTAINER_LOG_GLOB`, `CONTAINER_LOG_PARSER` (gia tri Docker dang bat, gia tri Kiri o dang comment).
- `README.md` — mot doan ngan ngay sau muc "docker compose logs -f temporal-worker": ba bien, cach lay thu muc bang `docker inspect`, xoa volume `fluent-bit-buffer`, lenh kiem tra bang `wget` trong container `loki`.
- `tests/test_observability_compose.py` — them 4 test (xem duoi).

Caller/contract: khong ham nao doi chu ky. Contract cong khai: bien moi cua compose (`CONTAINER_LOG_DIR`, `CONTAINER_LOG_GLOB`, `CONTAINER_LOG_PARSER`), khong them vao `config.py` (la bien cua compose, khong phai cua ung dung).

## Quyet dinh ky thuat (ladder)

- Khong tao file/helper moi o ma san pham. Mot parser `kiri_raw` them vao file co san la thay doi nho nhat dap ung duoc dinh dang Kiri.
- Chon parser qua `${CONTAINER_LOG_PARSER}` trong `Parser`: fluent-bit 4.2.0 thay the `${VAR}` o moi gia tri thuoc tinh (da kiem: chay that, xem bang chung). Khong can hai file cau hinh hay hai service.
- Duong dan trong container fluent-bit giu co dinh `/var/lib/docker/containers`; chi nguon mount (`CONTAINER_LOG_DIR`) doi. Vi vay khong dat bien nao thi cau hinh giong het truoc day tren Docker (mount, glob, parser deu la gia tri cu).
- Anchor YAML khong dung xuyen file nen ba overlay moi file co khoi `x-logging` rieng (4 dong), dung theo phase doc.
- Test dung `yaml.safe_load` (PyYAML la phu thuoc gian tiep da co trong `uv.lock`, qua cac goi khac; khong them dependency vi ngoai pham vi). Neu muon khai bao truc tiep thi do user/leader quyet.
- Regex parser: `(?<log>\{"timestamp":.*\})`. Moi service cua du an mo dau JSON bang `"timestamp"` (kiem tren log that cua control-plane, temporal-worker, playwright-worker, codex-bridge). Khong neo `^` vi header nhi phan dung truoc; neo vao `{"timestamp":` ben vung hon `[^{]*\{` khi byte header tinh co `{`.

## Bang chung thu parser ngoai tuyen

Dinh dang Kiri da xac minh lai bang `od -c` tren `container.log` cua `auto-at-ui-control-plane-1`: moi ban ghi la `\0\0\001\362\0\0\001\362\001\030` + vai byte timestamp nhi phan + dong stdout nguyen van + `\n`.

Chay 1 (`docker run --rm --name p3-parser-test`, image `fluent/fluent-bit:4.2.0` giong Dockerfile, mount chi-doc `/var/lib/kiri-daemon/.local/share/kiri/containers` vao `/logs`, cau hinh thu trong scratchpad, output `stdout json_lines`, khong DB, khong Loki, container da tu dung va khong con trong `docker ps -a`):
- Env: `CONTAINER_LOG_GLOB='[2a][c5]*/container.log'`, `CONTAINER_LOG_PARSER=kiri_raw` (substitution `${...}` ca trong `Path` lan `Parser` hoat dong).
- Log fluent-bit: ba dong `inotify_fs_add()` cho `/logs/2c97.../container.log` (control-plane), `/logs/a51e.../container.log` (playwright-worker), `/logs/25d9.../container.log` (container ngoai du an).
- Ket qua: 47 record ra; 34 `auto-at-control-plane`, 13 `auto-at-playwright-worker`. So dong JSON dau `{"timestamp"` trong file goc: 34 va 13 (khop 100%). 0 record thieu `event`; 0 record thieu `level`/`environment`; container ngoai du an (25d9, 6398 dong): 0 record; dong khong phai JSON (alembic, header-only do byte header trung `\n`): khong ra record nao.
- Mau record: `{"date":...,"service":"auto-at-control-plane","environment":"local","timestamp":"2026-12-13T12:50:17.869045+00:00","level":"info","trace_id":"...","correlation_id":"...","event":"api.request.completed","path":"/api/v1/projects",...}`.
- `--dry-run` tren `observability/fluent-bit/fluent-bit.conf` that (khong phai cau hinh thu), voi bo bien Docker (`docker`, `*/*-json.log`) va bo bien Kiri (`kiri_raw`, `*/container.log`): ca hai "configuration test is successful".

Chua do (khong tu y): parser `docker` mac dinh tren file Kiri (chi la suy luan tu dinh dang nhi phan, khong phai JSON); tren Docker that (KHONG DO — khong co engine Docker thuong).

Ghi chu ve timestamp: parser `docker` hien co `Time_Key time` ma khong co `Time_Format` nen fluent-bit khong lay gio tu log; record mang gio doc (`date` o tren la gio doc cua lan chay). Voi Kiri cung vay. Hau qua: do `Read_from_Head On`, log cu doc lai lan dau se mang gio luc doc, khong phai gio cu (co cung hanh vi tren Docker). Khong sua o phase nay; truong `timestamp` van nam trong dong log.

## Test that

```
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_observability_compose.py --basetemp=.pytest-artifacts/tmp-p3 -p no:cacheprovider -q
.....                                                                    [100%]
5 passed in 0.30s
```
4 test moi: `test_fluent_bit_reads_the_container_log_files_the_engine_writes` (Path/Parser/mount/env mac dinh, parser docker khong doi, `.env.example`), `test_kiri_parser_keeps_the_json_envelope_and_drops_the_binary_frame_header` (regex lay tu `parsers.conf`, header co `{`, dong alembic, JSON khong first-party, header cut), `test_every_service_bounds_its_container_log_file` (4 file compose, tap service khai bao lan dau chinh xac: base = tat ca, codex = {codex-bridge, claude-bridge}, agent-loop = {task-target}, spool-volume = {spool-init}; driver json-file, max-size 10m, max-file 3), `test_infrastructure_services_do_not_log_at_info` (Loki `log_level: warn`, retention van 720h, temporal `LOG_LEVEL: warn`).

```
$ uv run ruff check tests/test_observability_compose.py
All checks passed!

$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_codex_bridge_benchmark.py tests/test_rustfs_operation_storage.py -q
1 failed, 8 passed, 3 skipped in 32.39s
FAILED tests/test_codex_bridge_benchmark.py::test_offline_manifest_provenance_and_explicit_live_boundary
```
Lan that bai KHONG phai do phase nay: manifest `benchmark/vision/codex/manifest.json` da lech hash cho 5 nguon (`tests/test_codex_bridge_process.py`, `docker-compose.codex.yml`, `apps/control-plane/infrastructure/codex_bridge/process.py`, `workers/playwright/src/vision-http.ts`, `workers/playwright/src/vision-observability.spec.ts`). Hash cua `docker-compose.codex.yml` TRUOC khi toi sua (tinh lai bang cach go phan toi them) la `f86f4c27...`, khac manifest `885517a8...`, tuc la da lech tu cac thay doi chua commit san co. Toi khong restamp (ngoai pham vi file); sau cung phien chinh nen restamp manifest theo quy uoc "restamp khi nguon doi" (da co trong bo nho du an) — file codex.yml se doi hash them mot lan nua vi phan toi sua.

`docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude --profile codex config` (voi bien gia cho cac `:?`) chay duoc: 20 service, moi service co `logging` json-file (`config` la lenh doc, khong `up`).

`hgraph check` (khong `--changed`): `Khong co van de.`, exit code 0.

Cac ly do khac khong chay bo day du: khong chay ca bo pytest (47 phut, theo chi dan).

## Temporal

Image `temporalio/auto-setup:1.29.7`: `/etc/temporal/config/config_template.yaml` dong 3 co `level: {{ default .Env.LOG_LEVEL "info" }}` (doc bang `docker run --rm --entrypoint sh ... grep`). Vay `LOG_LEVEL=warn` duoc ho tro; da dat. Khong doi image.

## Gia tri bien cuoi cung cho Kiri (dat trong `.env` cua may nay)

```
CONTAINER_LOG_DIR=/var/lib/kiri-daemon/.local/share/kiri/containers
CONTAINER_LOG_GLOB=*/container.log
CONTAINER_LOG_PARSER=kiri_raw
```
Khong dat bien nao = Docker: `/var/lib/docker/containers`, `*/*-json.log`, `docker` (giong het truoc day).

## Phien chinh nen dung lai the nao

Toi khong chay `docker compose up/down/build/restart`, khong xoa volume. Cac buoc phien chinh (cac lenh compose can chinh `-f` theo bo file dang dung; vi du bo day du):

```
F="-f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.spool-volume.yml -f docker-compose.agent-loop.yml --profile claude"
# 1. dat ba bien Kiri o tren vao .env
# 2. dung fluent-bit va xoa volume de tail.db cu khong giu vi tri cua duong dan cu
docker compose $F stop fluent-bit
docker compose $F rm -f fluent-bit
docker volume rm auto-at-ui_fluent-bit-buffer
# 3. dung lai (build) fluent-bit va loki (conf thay trong image qua COPY), temporal (LOG_LEVEL), va cac service co logging moi
docker compose $F up -d --build fluent-bit loki temporal
docker compose $F up -d control-plane temporal-worker playwright-worker dashboard
# nhung service con lai (postgres, redis, rustfs, grafana, benchmark-target, task-target, bridge...) cung bi tao lai khi `up -d` vi `logging` doi
```
Kiem tra sau do:
- `docker logs auto-at-ui-fluent-bit-1 2>&1 | grep inotify_fs_add` phai thay file `container.log` cua container du an.
- `docker inspect -f '{{.HostConfig.LogConfig}}' auto-at-ui-control-plane-1` — phai la `{json-file map[max-file:3 max-size:10m]}`; neu Kiri bo qua thi tieu chi 10 ghi "dat o muc cau hinh, khong do duoc tren Kiri".
- Loki: truy van theo `X-Correlation-Id` tu dat bang `wget` trong container `loki` (lenh o README).
- Khi fluent-bit khoi dong lan dau voi `Read_from_Head On`, no doc lai toan bo log hien co cua cac container du an (log cu co the lon, vai MB; ghi lai o phase doc) voi gio la gio doc; Loki co the tra 400 cho dong qua cu (`reject_old_samples`) — chap nhan duoc theo phase doc.

## Rui ro con lai

- Tieu chi 1, 2, 5, 10 (log fluent-bit co dong theo doi file, Loki co du lieu, Loki khong ghi info, `LogConfig` tren Kiri) chi kiem duoc sau khi phien chinh dung lai; chua do o day.
- Header Kiri co the cat dong khi mot byte header trung `\n`; da phan tich khong mat record JSON vi phan JSON van nam tron mot dong, chi phan header thua thanh dong rac bi loai. Do tren 47/47 record.
- Dong JSON qua dai bi cat thanh nhieu khung (neu Kiri tach o gioi han nao do) se khong khop `.*\}` dung — khong gap trong mau; `Skip_Long_Lines On` van la gioi han.
- Duong dan log cua Kiri co the doi khi Kiri cap nhat; vi vay la bien.
- `restamp` manifest codex nhu o tren.

GRAPH_UPDATE
- graph da cap nhat: khong can — khong them/xoa file, khong doi quan he import (khong graph nao phu vung nay)
- file moi da dua vao graph: khong co
- hgraph check: `hgraph check — 10 graph, 745 file source / Khong co van de.` exit 0
