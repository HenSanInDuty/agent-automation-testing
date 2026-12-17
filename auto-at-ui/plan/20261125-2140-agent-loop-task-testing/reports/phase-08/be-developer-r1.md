STATUS: DONE

# Phase 08 — `AgentTaskTrace` v1 (be-developer, B1, vòng 1)

```
CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (chỉ mục của AGENTS.md; repo không có docs/api-conventions.md, brief chỉ liệt kê code-standards.md). Đã bám thêm 2-3 file cùng loại: application/vision_handoff.py, contracts/vision.py:500-518, application/vision_results.py
- graphs: vision-agent-loop, vision-exploration (đã đọc); graph mới agent-task-draft (do phase này lập)
- blast radius: brief trên 5 file đọc (vision_handoff, vision_task_assessment, vision_unit_of_work, vision.py, vision_results): 40 file bị phụ thuộc (depth 2) / 12 file phụ thuộc. Phase này KHÔNG sửa file nào trong số đó; chỉ thêm 4 file mới nên blast radius thực = 0 file hiện có
```

Kết quả: 40 test mới qua (kể cả 3 test DB thật), 101 test (mới + 3 nhóm hồi quy) qua, `ruff check .` sạch, `hgraph check` exit 0. Không `ASK_PM`, `ESCALATE`, `CONVENTION_ISSUE`.

## Impact inventory

### Database
**Database: không đụng.** Không bảng, cột, index, migration, backfill. Chỉ đọc `visual_exploration_sessions`, `visual_agent_steps`,
`visual_operations`, `visual_locator_evidence`, `visual_operation_frames` (qua repository có sẵn, scope tenant+project+session).
Consumer khác: không có (chưa file nào gọi `read_agent_task_trace`; phase 09-14 sẽ gọi).

### File & contract
| File | Việc | Lý do |
| --- | --- | --- |
| `packages/contracts/src/auto_at/contracts/agent_task_trace.py` | tạo | contract `AgentTaskTrace` v1, `extra="forbid"`, `trace_hash` (mẫu `contracts/vision.py:500-518`), mã từ chối, quyết định (c) trong docstring |
| `apps/control-plane/domain/agent_task_trace.py` | tạo | hàm dựng thuần `build_agent_task_trace` + `AgentTaskTraceRefused` (mã, step_index, operation_id) |
| `apps/control-plane/application/agent_task_trace.py` | tạo | `read_agent_task_trace(sessions, trace, scope)` + `AgentTaskTraceNotFound` |
| `tests/test_agent_task_trace.py` | tạo | 40 test |
| `docs/graphs/agent-task-draft.md` | tạo (hgraph) | graph mới; `docs/graphs/README.md` có thêm 1 dòng do hgraph tự ghi |

Không sửa: `vision.py`, `vision_worker.py`, `vision_handoff.py`, `vision_task_assessment.py`, `repositories.py` (đã có `agent_steps` ở `repositories.py:1278` và `snapshot`; graph `vision-agent-loop` ghi "chưa có" là ghi chú cũ), không sinh lại TS. Caller của hàm bị đổi chữ ký: không có (không đổi hàm nào). Public contract mới: `AgentTaskTrace`, `AgentTaskTraceStep`, `AgentTaskAssessmentCopy`, `TraceRefusalCode`. Không env var/config key mới.
Test hiện có phủ vùng này: `test_vision_agent_loop.py:1156` (scope `agent_steps`), `test_vision_handoff*.py` (handoff, không liên quan trace). Trước phase này chưa có test cho chuỗi tuyến tính.

## Quyết định (phase giao cho tôi)

1. **(c) `wait completed`: GIỮ.** Là operation có thật trong phiên, gói vết giữ nguyên lịch sử kèm `duration_ms`, không có locator; renderer (phase 11) quyết định có phát ra hay không. Lý do: bỏ về sau không cần đổi version gói vết, còn thêm lại thì cần. Ghi trong docstring contract (`agent_task_trace.py` dòng 13-17), test `test_case_c_...` kiểm cả chữ trong docstring. `wait` failed vẫn là `operation_failed`.
2. **(d) step `worker_result_mismatch`: mã `evidence_unavailable`** (không thêm mã mới cho ca này), kèm `step_index`. Ngoài dấu hiệu `stop_reason`, bộ dựng còn từ chối khi có operation `explore` không thuộc step nào (cùng hiện tượng, không cần dấu hiệu), đối chiếu số action đã chạy với số `operation_ids`, và `result.operation_id` với id trong step.
3. **Thêm một mã ngoài danh sách phase: `action_unsupported`** cho `back`/`close_popup` (agent dùng được, Playwright không có tương đương ổn định; từ chối thay vì bỏ lặng lẽ làm chuỗi ngắn đi). Thêm additive trong `Literal`, nếu PM muốn gộp vào `evidence_unavailable` thì đổi một dòng.
4. **Khung hình đã xoá (tombstone) và khung thiếu → `evidence_unavailable`** (ADR gọi là `evidence_expired`, nhưng mã này không có trong danh sách phase). Kiểm cả khung trước và sau của mọi bước.
5. **Thêm `target_url` vào gói vết** (ngoài danh sách trường của phase): `setup navigate` bị bỏ theo ca (a) nên không còn chỗ nào nói chuỗi bắt đầu ở đâu; renderer cần để `goto`. Lấy nguyên từ `visual_exploration_sessions.target_url` (đã lưu sẵn).
6. Gói vết nhận `task_assessment` ở mọi `status` (kể cả `not_achieved`); luật "chỉ `achieved` mới sinh draft" (Q9) để phase 14, ghi trong docstring contract.
7. Phiên không `completed`, không `agent_loop`, không có assessment hoặc assessment không khớp schema `v1` → `assessment_unavailable` (đúng bảng ADR). Chuỗi rỗng (không action nào chạy) → `evidence_unavailable`.
8. Thứ tự kiểm một operation giống `vision_handoff.py:30-48`: status → locator → frame → `dom_path`. `prepared/executing/unknown` → `action_outcome_unknown`; `failed/rejected` → `operation_failed`.

## Ladder (tái dùng, `file:line` đã tìm)

| Việc mới | Đã tìm để tái dùng | Kết luận |
| --- | --- | --- |
| Hash chuẩn tắc + validator kiểm hash | `contracts/vision.py:500-518` (`compute_hash`, `validate_hash`) | Tái dùng đúng mẫu (sha256 canonical JSON `sort_keys`, `separators=(",",":")`, `ensure_ascii=False`). Không tái dùng được code: `VisualLocatorHandoff` gắn `created_at`/`uuid4` và trường handoff. `vision_handoff.py:101-111` tự tính hash trong bộ dựng (nhân đôi); tôi để hash ở contract (`seal`) nên không nhân đôi |
| Mô tả locator | `contracts/vision.py` `VisualLocatorDescriptor` (đã validate, đã lọc nhạy cảm) | Dùng nguyên type, không dựng type mới |
| Kiểm tra check của assessment | `contracts/codex_bridge.py:469` `AgentTaskCheck`, `:466` `AGENT_TASK_CHECKS_MAX` | Dùng nguyên |
| Chữ ký assessment + facts | `domain/vision_task_assessment.py:12-50` (`_assessment`, `action_facts`) | Contract phản chiếu schema `v1`; test dựng assessment bằng chính `from_task_result`/`from_stop` |
| Đọc step + snapshot theo scope | `repositories.py:1278` `agent_steps`, `repositories.py:1297` `snapshot`, `repositories.py:1449` `SqlAlchemyVisionRepository.get`; UoW ở `vision_unit_of_work.py:517` | Dùng nguyên, không thêm hàm repository |
| Phát hiện action bị bỏ qua | `vision_results.py:36` (`skipped_reason`) | Cùng quy ước khoá |
| Thứ tự kiểm operation | `vision_handoff.py:30-48` | Mẫu logic; không import vì handoff dựng cây và dùng `uuid4()/now()` |
| Fixture test | `vision_trace_fixtures.py` (`frame`, `evolve`, `disposable_database`), `test_vision_agent_loop.py` (`run_agent`, `FakeWorker`, `step`, `typed`) | Test scope chạy vòng agent thật với worker giả trên Postgres 55437 thay vì tự seed bảng |

Không thêm abstraction ngoài: 1 exception, 1 hàm dựng, 1 hàm đọc, 6 model contract.

## Test: output thật

```
$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_trace.py -q -rs --basetemp=.pytest-artifacts/tmp-p08 -p no:cacheprovider
40 passed, 1 warning in 7.29s          (0 skipped; ba test DB chạy thật trên 127.0.0.1:55437)

$ CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_trace.py tests/test_vision_handoff.py \
    tests/test_vision_agent_task_assessment.py tests/test_vision_results.py -q -rs ...
101 passed, 2 warnings in 49.00s       (0 skipped)

$ uv run pytest tests/test_agent_boundaries.py tests/test_config.py -q
24 passed in 0.52s

$ uv run ruff check .
All checks passed!
```
Warning duy nhất của file mới: `PytestAssertRewriteWarning ... vision_trace_fixtures` (cùng mẫu `pytest_plugins` + import của `test_vision_handoff_repository.py`, có sẵn).

Ánh xạ tiêu chí → test:
- 1 contract: `test_trace_is_closed_versioned_and_its_hash_verifies`, `test_the_contract_itself_refuses_a_chain_the_builder_would_never_produce`
- 2 thứ tự: `test_steps_follow_step_index_then_operation_ids_...` (đồng thời khớp thứ tự `sequence`, xáo input không đổi kết quả), `test_many_actions_per_step_and_many_steps_keep_their_place`, `test_a_step_with_a_skipped_action_...`
- 3 từ chối đủ 7 mã: `test_a_session_that_is_not_a_completed_assessed_agent_loop_is_refused` (8 ca), `test_click_evidence_...` (7 ca: `locator_unavailable` x4, `ephemeral_locator`, `evidence_unavailable` x2), `test_case_d_an_operation_that_did_not_complete_...` (5 trạng thái), `test_a_missing_frame_row_or_operation_or_pairing_...`, `test_actions_with_no_stable_playwright_equivalent_...`; ca riêng `test_case_a_...`, `test_case_b_...`, `test_case_c_...`, `test_case_d_a_worker_result_mismatch_...`, `test_case_d_an_operation_that_did_not_complete_...`
- 4 không giá trị gõ/ref/toạ độ: `test_typed_text_refs_and_coordinates_never_reach_the_trace` (cả khi step log bị nhét `text`/`x`/`y`/`ref` thì không lọt; quét chuỗi mẫu và quét tên khoá)
- 5 hash: `test_the_hash_is_stable_and_follows_content_and_order` (hai lần dựng bằng nhau; đổi thứ tự, locator, `text_chars`, assessment, `intent_hash` đều đổi hash; action bị bỏ qua không đổi hash)
- 6 scope: `test_another_tenant_project_or_session_cannot_read_the_trace` (tenant khác, project khác, session khác → `AgentTaskTraceNotFound`), cùng `test_a_real_agent_session_reads_back_...` và `test_a_real_session_that_is_not_finished_is_refused_not_guessed` (vòng agent thật: có `setup` thật, `wait` bị bỏ qua thật sau `url_change`)
- 8 hồi quy: 101 passed ở trên.

Kiểm test có cắn: gỡ từng điều kiện rồi chạy lại (đã khôi phục, `diff` với bản gốc giống hệt): bỏ lọc `setup` → `test_case_a` đỏ; bỏ kiểm operation `explore` mồ côi → `test_case_d_a_worker_result_mismatch` đỏ; bỏ kiểm `stop_reason == worker_result_mismatch` → cùng test đỏ. (Mutation thứ tư, bỏ kiểm `dom_path`, tôi không chạy riêng; ca `{"strategy": "dom_path"}` trong `test_click_evidence_...` và `ephemeral locator` trong test contract phủ nó.)

## Phép đo thêm trên DB cục bộ (chỉ đọc, ngoài yêu cầu, để chắc bộ dựng không sai với dữ liệu thật)
Script scratch (không nằm trong repo) chạy `read_agent_task_trace` trên mọi phiên `agent_loop` của DB cục bộ `auto-at-ui-postgres-1`, giao dịch `READ ONLY`, rollback:
```
217 agent_loop sessions
  169  completed/assessed -> built
    3  completed/assessed -> refused operation_failed
   45  unavailable/no-assessment -> refused assessment_unavailable
step kinds in built traces: {'type': 104, 'click': 176, 'scroll': 101, 'wait': 28}
```
Mỗi trace dựng hai lần cho cùng `trace_hash`. Không phiên `completed` nào bị từ chối `evidence_unavailable`/`locator_unavailable`/`ephemeral_locator`: khớp spike phase 07 (0 `dom_path`, 106/106 khớp thứ tự). Phạm vi: chỉ DB cục bộ (fixture `task-ui` + các lượt đo), chưa có DB production.

## Rủi ro / việc để các phase sau (không chặn phase này)
- **Chữ do model viết trong `task_assessment` (`summary`, `checks[].evidence`) được chép nguyên vào gói vết.** Đã qua `redact_value` lúc lưu, nhưng redaction theo mẫu không biết giá trị tài khoản test; nếu agent viết "đã gõ Demo1234" thì chuỗi này nằm trong gói vết. Gói vết chỉ đọc trong bộ nhớ, ADR chỉ cấm giá trị lọt vào `provenance`/audit/log/`generation_requests`; phase 11/14 phải đảm bảo không đẩy `task_assessment` vào các nơi đó (nên chỉ lấy `trace_hash` + `session_id` cho `provenance`, đúng ADR). Test mới không khẳng định được điều này vì giá trị không có trong dữ liệu step.
- **hgraph không giải được import của ba file trùng tên `agent_task_trace.py`** (contract/domain/application; tương tự `vision.py` x4 ở graph cũ), nên cột "Import" của bảng graph để trống; `hgraph check` vẫn exit 0. Phase giao đặt đúng ba tên này nên tôi giữ; mô tả quan hệ ghi bằng chữ trong graph. Nếu muốn cột này có số liệu, đổi tên một trong ba file.
- `read_agent_task_trace` không kiểm quyền (RBAC) của người gọi; phase 14 phải kiểm trước khi gọi (ghi trong docstring).
- Giới hạn `max_length` của `steps` không đặt (nguồn đã bị chặn bởi giới hạn phiên); nếu API công khai trả nguyên gói vết thì phase 14 nên cân nhắc.

```
GRAPH_UPDATE
- graph đã cập nhật: agent-task-draft (mới, 10 file); docs/graphs/README.md (hgraph tự thêm 1 dòng). vision-exploration: không cần, không sửa file nào thuộc nó
- file mới đã đưa vào graph: packages/contracts/src/auto_at/contracts/agent_task_trace.py, apps/control-plane/domain/agent_task_trace.py, apps/control-plane/application/agent_task_trace.py, tests/test_agent_task_trace.py; thêm file hiện chưa thuộc graph nào theo phase: application/generation.py, application/vision_handoff.py, application/vision_source_renderer.py, domain/proposals.py, application/proposals.py, runners/ports.py
- hgraph check: "✔ Không có vấn đề." exit 0
- hgraph check --changed: exit 1, báo `uncovered-changed` cho 16 file KHÔNG phải của phase này (agent_loop.py, vision_agent_loop.py, codex_bridge.py, vision_worker.py, 6 test, 6 file worker TS) — dương tính giả đã biết với file tracked chưa commit (đường dẫn có tiền tố `auto-at-ui/` nên không khớp graph; mọi file đó đã thuộc graph vision-agent-loop/playwright-vision-worker/codex-bridge). Không file nào của phase 08 nằm trong danh sách; `hgraph which` xác nhận 4 file mới thuộc agent-task-draft
```

Dọn dẹp: không tiến trình/stack nào do tôi mở (chỉ dùng fixture Postgres 55437 và DB cục bộ có sẵn, chỉ đọc); database tạm của test do fixture tự DROP. Script scratch ở `C:/Users/hen/AppData/Local/Temp/claude/920469b1ee901aec/a84642a3-986e-4262-b312-f20b9851ee29/scratchpad/replay_local.py` (ngoài repo). Không commit.
