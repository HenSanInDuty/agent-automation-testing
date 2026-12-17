STATUS: DONE

CONTEXT_CHECK
- conventions: auto-at-ui/AGENTS.md (checks: ruff, pytest), docs/code-standards.md (qua brief hgraph; phase này không sửa source nên không áp dụng thêm)
- graphs: không graph nào phủ `plan/`; graph vision-agent-loop và vision-dashboard có drift (xem mục 7)
- blast radius: n/a (phase chỉ chuẩn bị commit, không sửa source)

## 1. Danh sách file
`git status --short`: 43 file sửa (M) + 14 mục mới (`??`, mở rộng bằng `git ls-files --others --exclude-standard` thành 23 file). Không có file bị xoá. `benchmark/vision/visual-buttons/*.json` hiện KHÔNG bị sửa (không xuất hiện trong status), vẫn loại trừ theo yêu cầu. Ignored (`!!`): `.env`, `apps/control-plane/.env`, `.pytest-artifacts/`, `.pytest_cache/`, `.ruff_cache/`, `.venv/`, `__pycache__/` ... đều không nằm trong commit nào.

## 2. Lệnh và output
```
$ uv run python .pytest-artifacts/refresh_manifest.py
0 refreshed:
$ uv run ruff check .
All checks passed!
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_codex_bridge_benchmark.py -q --basetemp=.pytest-artifacts/tmp-p1 -p no:cacheprovider
..s.....ss                                                               [100%]
7 passed, 3 skipped in 0.47s
```
Manifest đã khớp source (0 file cần refresh); `git diff --stat` manifest: 15 dòng +/-, là thay đổi chưa commit từ lần refresh trước.

## 3. Rà bí mật
- Tên file: không `.env*`, `*.pem`, `*.key`, token, secret, `.pytest-artifacts` trong danh sách commit (grep rỗng).
- Nội dung file mới + diff: không khoá riêng, `AKIA`, `sk-`, `ghp_`, bearer token. Chỉ khớp mẫu `password=`/`secret=` ở chỗ là văn bản mô tả hoặc test dữ liệu giả: `tests/test_vision_agent_task_assessment.py:154,197,199` (`fixture-only`, `hunter2` là chuỗi test redaction), `benchmarks/targets/task-ui/server.mjs:12`.
- Fixture công khai (không phải secret): `Demo1234`/`demo` tại `benchmarks/targets/task-ui/server.mjs:12`, `benchmarks/targets/task-ui/README.md:26`, `benchmarks/task-ui/tasks.v1.json:15`, `tests/test_task_stability.py:47,49`, `workers/playwright/src/vision-agent-mode.spec.ts` (diff), `plan/.../plan.md:108,143,170`, `phase-05-run-on-real-fe.md:65`. `vision-fixture-only`: `plan/.../plan.md:143` (lệnh docker run).

## 4. Kế hoạch commit (thứ tự áp dụng)
Mỗi commit có `commit-NN.paths` và `commit-NN.msg` cùng thư mục báo cáo.
| NN | Tiêu đề | File |
|---|---|---:|
| 01 | fix: harden the Codex bridge spool, doctor and worker open for Kiri | 6 |
| 02 | feat: add agent-loop task assessment and owned test target flag | 30 |
| 03 | feat: show the task assessment and owned-target flag in the dashboard | 11 |
| 04 | test: add task-ui fixture target and agent-loop stability harness | 9 |
| 05 | docs: record ADR-046 and the agent-loop task testing plan | 10 |

Ghi chú phân chia:
- 01: spool.py, doctor.py, vision_worker.py (retry mở phiên khi worker khởi động lại) cùng test của chúng (`test_codex_bridge_spool`, `test_codex_bridge_qualification`, `test_vision_operation_transport`). Không phụ thuộc file của commit sau.
- 02: BE + worker TS: contract (`codex_bridge.py` chứa cả `owned_test_target` lẫn `AgentTaskCheck`: một file, không tách hunk), prompt v3, safety, loop, results, ports, models/repo/uow, migration `c8d0e2f4a6b8`, routes, 6 file worker TS (trừ `vision-dashboard.spec.ts`), mọi test Python liên quan. `test_vision_handoff_repository.py` đổi head migration nên ở đây.
- 03: dashboard + `workers/playwright/src/vision-dashboard.spec.ts` (e2e dashboard, nằm trong thư mục worker nhưng thuộc chủ đề dashboard) + `manifest.json`.
- Lý do manifest ở 03: manifest ghim hash của file ở 01 (spool, doctor, 2 test), 02 (contract `codex_bridge.py`, vision-dom/operations/contract.generated) và 03 (`vision-dashboard.spec.ts`). Một file không tách được, nên đặt vào commit cuối đụng source được ghim. Hệ quả: `test_codex_bridge_benchmark.py` chỉ xanh từ commit 03 trở đi; checkout tại 01 hoặc 02 thì test này đỏ (chỉ ảnh hưởng bisect, không ảnh hưởng HEAD).
- 04: fixture task-ui, runner, 2 compose, test của harness. Chỉ dùng `redact_generation_request` đã có sẵn.
- 05: ADR-046, `plan.md` + 6 `phase-*.md` của thư mục plan mới, và 2 plan cũ được sửa.
- Loại trừ: `benchmark/vision/visual-buttons/*.json`, `plan/20261125-2140-agent-loop-task-testing/reports/` (gồm `phase-00/pm-r1.md`, thư mục này), `progress.html` (chưa tồn tại), mọi thứ gitignore.

## 5. Tự kiểm (script `mk.py` trong scratchpad)
```
total 66 unique 66
dupes 0
union==expected True
missing []
per commit: 1=6, 2=30, 3=11, 4=9, 5=10
leftover (status ngoài danh sách commit): chỉ gồm reports/phase-00/pm-r1.md và reports/phase-01/commit-0N.{msg,paths}
```
66 = 43 sửa + 23 mới (đã trừ 0 file loại trừ đang có thay đổi). File paths dùng `/`, tiền tố `auto-at-ui/`, không CR, không dòng trống. Mọi file tồn tại.

File còn lại sau cả 5 commit (mong đợi): `plan/20261125-2140-agent-loop-task-testing/reports/` (untracked, cố ý) và, nếu test ghi đè, `benchmark/vision/visual-buttons/*.json`. Không gì khác.

## 6. Lưu ý
- Cảnh báo `LF will be replaced by CRLF` của git: autocrlf trên Windows, không phải lỗi.
- Thêm `--pathspec-from-file` dùng `git add --pathspec-from-file=<file>` chạy từ repo root; dùng `--pathspec-file-nul` không cần.
- Test hash manifest là điều kiện cần giữ: nếu sau khi tôi chạy refresh mà source đổi tiếp, phải refresh lại trước commit 03.

## 7. `hgraph check --changed` (exit 1, nguyên văn rút gọn; chưa sửa graph vì phase file cấm)
```
File vừa đổi: 49
✖ [drift] vision-agent-loop
  apps/control-plane/domain/vision_task_assessment.py
  tests/test_vision_agent_task_assessment.py
✖ [drift] vision-dashboard
  apps/dashboard/app/components/agent-ui.tsx
  apps/dashboard/app/components/section.tsx
  apps/dashboard/app/components/vision-task-assessment.tsx
  apps/dashboard/app/components/vision-task-assessment-model.ts
✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào
  (nhiều file apps/control-plane/..., apps/dashboard/..., packages/contracts/..., tests/..., ~37 file)
```
Hai file mới BE (`vision_task_assessment.py`, test) và 2 file dashboard mới chưa vào graph `vision-agent-loop` / `vision-dashboard`; `agent-ui.tsx` và `section.tsx` được thêm bởi drift (import mới). Đề xuất: một phase riêng chạy `hgraph add`/`hgraph sync <slug> --apply`. Không chặn commit.
