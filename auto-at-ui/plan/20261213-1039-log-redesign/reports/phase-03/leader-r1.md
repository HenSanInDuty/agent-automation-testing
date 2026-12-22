STATUS: PASS

# Leader review, phase 3 (B3) log pipeline, r1

VERDICT: PASS
CONVENTION: AGENTS.md (Code organization rules: compose variables not in config.py; Boundaries requiring user direction: Loki retention untouched) and docs/code-standards.md (pointer to AGENTS.md) - khop. Khong co convention rieng cho compose/observability, so voi pattern san co.
GRAPH: `hgraph check` -> "10 graph, 745 file source / Khong co van de.", exit 0. Khong co file moi. Dev co CONTEXT_CHECK + GRAPH_UPDATE.

BLOCKING: khong co.

## Kiem dac biet
1. Mac dinh giu nguyen. `docker compose --env-file <rong> -f 4 file --profile claude --profile codex config --format json` (bien bat buoc dat gia): fluent-bit env `{CONTAINER_LOG_GLOB: '*/*-json.log', CONTAINER_LOG_PARSER: 'docker'}`, mount `/var/lib/docker/containers -> /var/lib/docker/containers`, `fluent-bit-buffer -> /buffers`. fluent-bit.conf van co `Read_from_Head On`, `DB /buffers/tail.db`, `Refresh_Interval 5`, `Labels service=$service,environment=$environment,level=$level`, `Tag docker.*`. Parser `docker` khong doi (diff chi them).
2. `kiri_raw`: `Regex (?<log>\{"timestamp":.*\})`, chi giu envelope JSON first-party; dong khong khop ra record `log` tho, roi bi `redact.lua` loai vi thieu service/environment/level (redact.lua kiem 3 truong chuoi). `redact.lua` khong doi (`git diff --quiet` exit 0). Bang chung ngoai tuyen cua dev: 47/47 record, 0 record tu container ngoai du an. Loki dang chay tra service auto-at-codex-bridge 68, control-plane 43, playwright-worker 13, temporal-worker 23 (15m).
3. Logging: config that (20 service) khong con service nao thieu `logging`; Loki `docker inspect` -> `{json-file map[max-file:3 max-size:10m]}`. Overlay chi khai lai cho codex-bridge, claude-bridge, task-target, spool-init (khai bao lan dau); `control-plane` trong codex.yml/agent-loop.yml khong khai lai thua. Test `test_every_service_bounds_its_container_log_file` doc YAML bang `yaml.safe_load`, tinh tap "khai bao lan dau" tu file that, ghim tap ky vong cho 3 overlay, so `driver` va `options` dung gia tri: khong tautology (xoa `logging` o bat ky service nao -> fail).
4. Loki: diff chi them `log_level: warn`; test ghim `retention_period == "720h"`.
5. Temporal: `LOG_LEVEL: warn` o service `temporal` (image `temporalio/auto-setup:1.29.7`); dev xac nhan template `level: {{ default .Env.LOG_LEVEL "info" }}` trong image. Config that cho `LOG_LEVEL=warn`.
6. `.env.example`: ba bien + comment Kiri, khong co bi mat. README: doan moi dung; lenh `wget` voi `%2B` chay duoc (toi thu cung kieu URL trong container loki, co ket qua).
7. PyYAML: khong co trong `pyproject.toml`, chi gian tiep trong `uv.lock`; `uv run pytest` chay duoc. Ghi nhan: neu muon ben, them `pyyaml` vao nhom dev; khong chan.

## Ponytail pass
Khong co delete:/yagni:/stdlib:/native:/dependency ngoai plan.
- docker-compose.yml (fluent-bit environment): shrink: bien thu ba `CONTAINER_LOG_PARSER` ngoai hai bien plan neu. Can thiet vi dinh dang Kiri khac (plan buoc 1 cho phep doi parser trong phase); giu.
- .env.example: shrink: ba dong gia tri Docker lap lai mac dinh da co trong compose. Neu user chep .env.example len Kiri phai sua tay; co the comment ba dong. Khong chan.

## OPTIONAL
- Plan QA: truy van `count_over_time({service!~"auto-at-.+"}[15m])` tra 400 o Loki (can it nhat mot matcher duong; chi matcher phu dinh khong hop le). Phase 7 nen dung `{service=~".+", service!~"auto-at-.+"}` hoac tuong tu. Khong phai loi cua phase nay.
- Timestamp tu `Time_Key` khong dung (da biet, dev ghi); log doc lai lan dau mang gio luc doc.
- Manifest codex lech hash: phase 7 restamp (da biet, khong tinh).

## Scope
Phan phase 3 trong 10 file diff deu dung pham vi. Thay doi san co khong thuoc phase (khong review): `.env.example` (TEMPORAL_MAX_CONCURRENT_RUNS, CHECKLIST_REQUIRE_SECOND_APPROVER), README muc checklist, codex.yml `restart: unless-stopped`. Khong sua redact.lua, Grafana dashboard, docker-compose.dev.yml (chi ghi de volume/command cua control-plane).

## EVIDENCE
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_observability_compose.py --basetemp=.pytest-artifacts/tmp-p3-leader -p no:cacheprovider` -> `5 passed in 0.32s`
- `uv run ruff check tests/test_observability_compose.py` -> All checks passed!
- `hgraph check` -> Khong co van de, exit 0
- docker compose config (doc): xem muc 1 va 3.
- Chua do (ngoai luot review): Docker engine thuong (KHONG DO), anh Grafana (phien chinh/QA).
