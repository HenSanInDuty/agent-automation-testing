# Mốc test trước phase 1 (2026-12-13, cây làm việc `feat/agent-live-display` có thay đổi chưa commit)

| Bộ | Kết quả | Chi tiết |
|---|---|---|
| `uv run ruff check .` | 1 lỗi sẵn | E501 `benchmark/vision/accuracy/run.py:292` (104 > 100) — `base-ruff.txt` |
| `uv run pytest` (Postgres tạm 55437, `CODEX_BRIDGE_ENABLED=false`) | 3 failed, 4261 passed, 39 skipped, 4 xfailed (47m43s) | `base-pytest.txt` |
| `apps/dashboard` `npm test` | 236 pass, 0 fail | `base-dashboard.txt` |
| `workers/playwright` `tsc --noEmit` | sạch | `base-worker-tsc.txt` |
| `workers/playwright` `playwright test` | 2 failed, 695 passed, 336 skipped | `base-worker-test.txt` |

## Test hỏng sẵn (không tính là lỗi do plan)

pytest:
- `tests/test_checklist_analysis_contract.py::test_a_job_outside_the_closed_envelope_is_rejected[changes0]`
- `tests/test_checklist_phase10_qa.py::test_qa_dump_sources_for_the_worker_check`
- `tests/test_vision_benchmark.py::test_gehihi_manifest_provenance_and_mocked_response_gates`

playwright worker:
- `src/execute-results.spec.ts:79` names attachment kinds after the test, slugged and numbered when they repeat
- `src/vision-agent-mode.qa.spec.ts:217` QA-W08 type with Vietnamese diacritics, tabs and a 1000-char value

Test bị skip: chủ yếu "bridge process runs in the Linux container" (chỉ chạy trong container Linux).
