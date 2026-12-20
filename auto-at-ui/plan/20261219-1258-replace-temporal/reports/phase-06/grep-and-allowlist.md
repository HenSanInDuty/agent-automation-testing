# Phase 6: grep `temporal` và danh sách cho phép (AC 1)

Lệnh (trong `auto-at-ui/`, chạy lúc 2026-12-19 sau khi sửa xong):

```
grep -rIl -i temporal --exclude=.env --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  --exclude-dir=.next --exclude-dir=.pytest_cache --exclude-dir=.pytest-artifacts --exclude-dir=plan \
  --exclude-dir=benchmark --exclude-dir=qa --exclude-dir=tmp .
```

Kết quả: 20 file. Đối chiếu với danh sách cố định của AC 1 (ADR lịch sử `002-local-temporal-workflow-backend`,
`002-generated-test-authority`, `005`, `029`, `038`, `040`, `041`, `044`, `047`, `049`, `051`, `053`;
`docs/milestone/phase-03-durable-orchestration.md`; `docs/plans/**`; `docs/hoppscotch/*.json`; test khẳng định vắng mặt
và `test_qa_p13_review_guards.py`).

| File | Số dòng | Lý do còn chữ "temporal" | Trong danh sách AC 1 |
|---|---|---|---|
| `docs/adr/002-local-temporal-workflow-backend.md` | 8 | ADR gốc, nay `Superseded by ADR-053`; nội dung giữ nguyên | có |
| `docs/adr/002-generated-test-authority.md` | 1 | `:51` "Temporal workflow input and history"; cấm sửa, `tests/test_qa_p13_review_guards.py:422` bám từng chữ | có |
| `docs/adr/005-proposed-deployment-and-tenant-isolation.md` | 2 | lịch sử + một dòng ghi chú ADR-053 | có |
| `docs/adr/029-heartbeat-replacement-read-race.md` | 2 | lịch sử + ghi chú | có |
| `docs/adr/038-vision-agent-loop-engine.md` | 2 | lịch sử + ghi chú | có |
| `docs/adr/040-agent-loop-accuracy-evidence-flags.md` | 4 | lịch sử + ghi chú | có |
| `docs/adr/041-bridge-receipt-clock-skew-tolerance.md` | 2 | lịch sử + ghi chú | có |
| `docs/adr/044-skip-unreachable-branch.md` | 2 | lịch sử + ghi chú | có |
| `docs/adr/047-assessment-to-playwright-draft.md` | 11 | lịch sử (bảng nơi lưu source, mô tả history Temporal 24h) + ghi chú; `tests/test_qa_p15c_fixes.py` đọc file này nên chỉ thêm một dòng ghi chú, không sửa bảng | có |
| `docs/adr/049-checklist-driven-testing.md` | 3 | lịch sử + ghi chú | có |
| `docs/adr/051-log-design.md` | 8 | lịch sử + ghi chú | có |
| `docs/adr/053-postgres-run-dispatch.md` | 28 | ADR thay thế: phải nêu cái bị thay | có |
| `docs/milestone/phase-03-durable-orchestration.md` | 5 | lịch sử mốc 2026-07-23, cấm sửa | có |
| `docs/plans/dashboard-ui-ux-milestones.md` | 5 | `docs/plans/**`, lịch sử, cấm sửa | có |
| `docs/plans/test-generation-agent/phase-04-dashboard-and-end-to-end-quality.md` | 1 | `docs/plans/**`, lịch sử, cấm sửa | có |
| `docs/hoppscotch/auto-at-phase-1.postman_collection.json` | 2 | bộ sưu tập request cũ ("Temporal mode"), cấm sửa | có |
| `tests/test_config.py` | 4 | `test_settings_has_no_temporal_keys_and_ignores_a_leftover_env_value` (phase 4): khẳng định vắng mặt | có (test `Settings` ở phase 4) |
| `tests/test_observability_compose.py` | 4 | `test_no_temporal_service_or_volume_is_left_in_compose` và `test_the_worker_service_is_job_worker_in_every_compose_file` (phase 4, 5): khẳng định vắng mặt | có |
| `tests/test_qa_p13_review_guards.py` | 1 | `:422` anchor `"- Temporal workflow input and history;\n"` để dựng lại ADR-002-generated; không sửa | có |
| `tests/test_run_dispatch.py` | 2 | `:1099` tên và `:1102` giá trị `"temporalio"` của `test_the_dispatch_core_has_no_temporal_import_and_reads_no_environment` (phase 2): test khẳng định vắng mặt | **KHÔNG** (xem dưới) |

## File đã sửa để thoát khỏi grep (không nằm trong danh sách)

| File | Chỗ sửa |
|---|---|
| `README.md` | bảng stack (`:27`), đoạn Temporal UI 8080, lệnh `build`/`stop`/`logs` dùng `job-worker`, ghi chú volume backup, khoá `RUN_DISPATCH_MAX_CONCURRENT_RUNS` |
| `AGENTS.md` | đúng hai chỗ K5 (`:76`, `:82`); chữ "Temporal" không còn |
| `docs/code-standards.md` | `:15` bỏ chữ Temporal |
| `docs/operations.md`, `docs/architecture.md`, `docs/architecture-implementation.md`, `docs/system-flow.md`, `docs/system-flow.html`, `docs/vision-agent-operations.md`, `docs/claude-local-bridge.md`, `docs/codex-local-bridge.md` | theo mục 2g của khảo sát; `codex-local-bridge.md:116` bỏ `temporal-postgres` khỏi `up -d --wait`, `:227` và `:238` thành truy vấn ClickHouse (`service IN ('auto-at-job-worker','auto-at-codex-bridge') AND job_id = ...`) |
| `docs/graphs/*.md` (8 file) | `hgraph sync --apply`, rồi sửa tay phần mô tả: `temporal_worker.py` thành `job_worker.py`, `temporal-worker` thành `job-worker`, "Thay Temporal" thành "Đã thay workflow engine cũ" |
| `apps/control-plane/config.py:177` | chỉ comment: bỏ cụm "that replaces Temporal" |
| `apps/control-plane/infrastructure/workflows/run_dispatch.py:1,208` | chỉ docstring/comment: bỏ "replaces Temporal", "old Temporal activity" thành "earlier dispatch activity" (không đổi hành vi; không nằm trong băm của `benchmark/vision/codex/manifest.json`) |
| `tests/test_outbox_publishing.py:252`, `tests/test_qa_p01_outbox_claim.py:1` | chỉ docstring |
| `tests/test_run_dispatch.py:1092-1093` | bỏ hai tham số `temporal_max_concurrent_runs=...` vô nghĩa (đã báo ở phase 4); test vẫn đúng ý |

## Một file còn lại ngoài danh sách cố định: cần leader quyết

`tests/test_run_dispatch.py` còn hai dòng (`:1099`, `:1102`), cả hai thuộc đúng một test khẳng định `run_dispatch.py` không import `temporalio`
(loại test mà AC 1 mô tả là được phép). Danh sách cố định không nêu tên file này (chỉ nêu `test_observability_compose.py`,
test `Settings`, `test_qa_p13_review_guards.py`). Tôi không tự thêm vào danh sách (AC 1 cấm). Hai lối ra, chọn một:
(a) leader thêm `tests/test_run_dispatch.py` vào danh sách cố định (test này không thể viết mà không có chữ đó);
(b) xoá test (ý của nó đã được `pyproject.toml`/`uv.lock` không còn `temporalio` và `test_config.py` bảo vệ). Tôi chưa làm (b) vì xoá test là
quyết định của leader.

## Ngoài `grep` (vùng cấm, ghi lại)

`benchmark/vision/accuracy/round_v4.py:53,109,181` còn `"temporal-worker"` và `auto-at-ui-temporal-worker-1` (khoá service và tên container cho `docker exec`).
`benchmark/**` bị cấm ở phase này; script sẽ hỏng khi chạy lại sau khi stack đổi tên thành `job-worker`. Đã ghi ở báo cáo phase 5; cần một sửa nhỏ riêng nếu còn dùng.
