STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (chỉ mục trỏ AGENTS.md); repo không có docs/api-conventions.md (đúng như phase ghi)
- graphs: vision-exploration, agent-task-draft (đã đọc/cập nhật)
- blast radius: hgraph brief theo đường dẫn tôi gõ sai (`routes/vision.py` thay vì `api/v1/routes/vision.py`) nên báo 0; dùng `hgraph which` sau đó: routes/vision.py, repositories.py -> vision-exploration; config.py -> codex-bridge, vision-agent-loop, vision-exploration. Ghi nhận: CONTEXT_CHECK = ok.

## Impact inventory
- Database: không đụng (không bảng/cột/migration mới). Truy vấn mới lọc cột sẵn có `tenant_id`, `project_id`, `target_url`, `intent_hash`, `exploration_engine`. `project_id` và `tenant_id` đã có index; (`target_url`, `intent_hash`) không có index riêng nhưng đã thu hẹp theo tenant+project trước. Không cần index ở quy mô hiện tại; nếu một project có hàng chục nghìn phiên thì nên đo lại (không tự thêm, báo ESCALATE khi đó). Consumer khác: không (chỉ đọc).
- File: tạo `application/agent_task_consistency.py`, `tests/test_agent_task_consistency.py`; sửa `api/v1/routes/vision.py` (route + response model), `config.py` (1 trường), `infrastructure/persistence/repositories.py` (1 hàm đọc). Không sửa `domain/ports.py` (các application khác như agent_task_trace.py nhận repository dạng duck-typed, không có port cho `SqlAlchemyVisionRepository`).
- Contract mới: `GET /api/v1/vision/explorations/{session_id}/consistency`; env `AGENT_TASK_CONSISTENCY_THRESHOLD` (qua Settings, mặc định 0.9, 0 < x <= 1). Không đổi chữ ký hàm cũ (không caller nào bị ảnh hưởng).

## Diff
```
 api/v1/routes/vision.py                     | 47 +++
 config.py                                   |  3 +
 infrastructure/persistence/repositories.py  | 18 +
 (3 files changed, 68 insertions)
  83 apps/control-plane/application/agent_task_consistency.py
 262 tests/test_agent_task_consistency.py
```

## Hành vi
- `reasons` (danh sách, thứ tự cố định): `modal_not_achieved`, `source_not_modal`, `assessment_inconsistent`; `eligible = reasons rỗng`. Phiên nguồn không có assessment/không `completed` => `source_not_modal` (source_status=null). Nhóm rỗng => agreement null + `assessment_inconsistent`.
- Mẫu: chỉ phiên `state=completed`, `exploration_engine=agent_loop`, `task_assessment.status` hợp lệ. `group_sessions` đếm cả phiên bị loại để người duyệt thấy chênh lệch.
- `status_counts` luôn đủ 4 trạng thái (kể cả 0); `modal_status` hoà thì lấy theo thứ tự chữ cái (đúng `stability.py:138`). `small_sample=true` khi dưới 3 phiên đã đánh giá. `notice` nói rõ đồng thuận chỉ giảm nhiễu, không phải bằng chứng đúng; không dùng từ "verified"/"xác minh" (test kiểm).
- 404 không phân biệt: tái dùng `VisionReplay._session(..., Permission.READ)` (cùng luật như `/result`: thiếu phiên, tenant/project khác, service principal đều 404).

## Ladder (đã tìm để tái dùng)
- Route: mẫu `routes/vision.py:805-828` (`get_result`): cùng khối `transactional_session` + REPEATABLE READ + `VisionReplayNotFoundError` -> 404 + `Cache-Control: private, no-store`.
- Quyền/404: `application/vision_replay.py:91-101` (`_session`) dùng lại, không viết lần hai.
- Đọc phiên: `SqlAlchemyVisionRepository.get/list` (`repositories.py:1449-1477`) không lọc theo target_url/intent_hash/engine nên thêm `list_same_task` (cùng file, ngay dưới `list`); lọc ở SQL thay vì kéo cả project.
- Công thức: `benchmark/task_ui/stability.py:138-146` viết lại ở application (không import); test đối chiếu với `stability._task_stats`.
- Ngưỡng: `stability.py:23` (0.9) -> `config.py` trường mới; test khẳng định mặc định bằng `stability.STABLE_THRESHOLD`.
- Tập trạng thái: `domain/vision_task_assessment.py` `ASSESSMENT_STATUSES`.
- Fixture test: `tests/vision_trace_fixtures.py` (`disposable_database`, `session_values`), mẫu client `tests/test_vision_results.py:68-82`.
- Không thêm port, abstraction, lớp trung gian.

Comment `ponytail:` đã thêm: 1 (`agent_task_consistency.py`, ở chỗ tái dùng `VisionReplay._session`).

## Output thật
`uv run ruff check .` -> `All checks passed!`

`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_consistency.py tests/test_vision_routes.py tests/test_vision_results.py tests/test_agent_task_trace.py -q --basetemp=.pytest-artifacts/tmp-p09 -p no:cacheprovider -rs`
-> `88 passed, 2 warnings in 42.96s`; **0 skipped** (`-rs` không in dòng SKIPPED nào; fixture Postgres 55437 được dùng thật cho các test DB/HTTP).
Ghi chú: chạy test_agent_task_consistency.py mà thiếu `CODEX_BRIDGE_ENABLED=false` thì collection lỗi ở `from main import app` (Settings của máy dev bật codex bridge); cùng hiện tượng với các test route hiện có, không do phase này.

Manifest: `benchmark/vision/codex/manifest.json` không ghim `routes/vision.py`, `repositories.py`, `config.py` (grep 0 khớp) nên KHÔNG chạy `refresh_manifest.py` và không chạy `test_codex_bridge_benchmark.py`.

## Graph
GRAPH_UPDATE
- graph đã cập nhật: agent-task-draft (add 2 file, sync), vision-exploration (sync: thêm `application/agent_task_consistency.py` và `domain/vision_task_assessment.py`, file của phase 02 vốn chưa khai; không xoá path nào)
- file mới đã đưa vào graph: apps/control-plane/application/agent_task_consistency.py, tests/test_agent_task_consistency.py
- `hgraph check`: `8 graph, 537 file source — Không có vấn đề.` (exit 0)
- `hgraph check --changed`: vẫn exit 1, `uncovered-changed` với 19 file tiền tố `auto-at-ui/` (dương tính giả đã biết do file tracked chưa commit): agents/prompts/agent_loop.py, application/vision_agent_loop.py, contracts codex_bridge.py + vision_worker.py, tests (agent_loop_bridge, agent_loop_prompt, codex_bridge_contracts, qa_r11, vision_agent_loop, vision_worker_contracts), 7 file workers/playwright, **và 3 file của phase 09: api/v1/routes/vision.py, config.py, infrastructure/persistence/repositories.py**. Cả 3 đã được graph phủ (`hgraph which` -> vision-exploration; config.py thêm codex-bridge, vision-agent-loop), nên là dương tính giả do tiền tố; 2 file mới của phase 09 không bị báo.

## ASK_PM / ESCALATE / CONVENTION_ISSUE
Không có.
