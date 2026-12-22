STATUS: ESCALATE

# Phase 12 — be-developer-junior r1: audit event cho PUT project policy

CONTEXT_CHECK: ok

## CONTEXT_CHECK
- conventions: `AGENTS.md` (đọc nguyên văn) và `docs/code-standards.md` (chỉ là chỉ mục, trỏ về AGENTS.md). Không có CONVENTION_ISSUE.
- graphs: `vision-exploration` (phase 12 yêu cầu; đọc `docs/graphs/vision-exploration.md`).
- blast radius: hgraph brief báo 0 file bị phụ thuộc (depth 2); 11 file nền (`config.py`, `repositories.py`, `session.py`, ...). Không đổi chữ ký hàm nào.

## Thay đổi đã làm

### Sửa `apps/control-plane/api/v1/routes/generation.py` (chỉ hàm `set_policy` + 1 import)
- Trước khi sửa: `git diff -- routes/generation.py` rỗng, không có thay đổi chờ từ phase trước.
- Thêm `from domain.runs import AuditEvent` (dòng 21).
- Trong `with transactional_session(...)`: `get_policy` đọc giá trị cũ trước, `set_policy` giữ nguyên chữ ký, rồi `SqlAlchemyAuditEventRepository(session).append(AuditEvent(...))` trong cùng transaction.
  - `action`: `project_policy.updated` khi cờ không đổi (kể cả bỏ trống); `project_policy.owned_test_target.enabled` khi false→true; `.disabled` khi true→false.
  - `actor` = `principal.subject`; `tenant_id` = tenant; `entity_type="project_execution_policy"`; `entity_id=project_id`; `correlation_id=uuid4()` (theo quyết định của plan, request không mang correlation id).
  - Không có payload, hash, origin hay giá trị cờ trong event.
- Response (`PolicyRequest`), quyền (`MANAGE_PROJECT`), nhánh 404 và quy tắc "bỏ trống giữ giá trị cũ" không đổi.
- Ghi chú: route này đã gọi repository trực tiếp từ trước (`SqlAlchemyGenerationRepository(session)`); phase 12 theo đúng mẫu đó, không mở rộng thêm.

### Tạo `tests/test_generation_policy_audit.py` (14 test HTTP, không DB)
- Fake transaction: ghi được stage và chỉ publish khi commit, exception thì bỏ, để kiểm chứng rollback thật.
- Phủ ca 1: bật/tắt/không đổi/bỏ trống/lần đầu bật; ca 2: actor = subject, tenant, entity_type, entity_id, correlation_id UUID v4, không chứa origin; mỗi request một correlation_id; tenant-scoped.
- Phủ ca 3: 401/404 (thiếu header, contributor, viewer, origin `javascript:` và có path) không ghi event, không đổi policy; `set_policy` lỗi → 500, không event; `append` lỗi → 500, policy cũng không được commit (cùng transaction).

### Graph
- `hgraph add vision-exploration tests/test_generation_policy_audit.py` → `docs/graphs/vision-exploration.md` (dòng 138 và 254, role test).

## Kiểm chứng (output thật)

`uv run ruff check .`
```
All checks passed!
RUFF_RC=0
```

`uv run pytest tests/test_generation_policy_audit.py -q --basetemp <scratchpad>/pt-p12`
```
..............                                                           [100%]
14 passed, 1 warning in 2.41s
```

Bộ 5 file yêu cầu (có `CODEX_BRIDGE_ENABLED=false`, xem mục Môi trường):
```
FAILED tests/test_vision_tree_capacity.py::test_project_policy_capacity_http_round_trip_and_enforcement
1 failed, 102 passed, 2 warnings in 28.62s
```
Lỗi:
```
apps\control-plane\api\v1\routes\generation.py:186: in set_policy
    SqlAlchemyAuditEventRepository(session).append(AuditEvent(
...
E       AttributeError: 'NoneType' object has no attribute 'add'
apps\control-plane\infrastructure\persistence\repositories.py:760: AttributeError
```
Nguyên nhân: test này monkeypatch `generation.SqlAlchemyGenerationRepository`, `create_session_factory` và `transactional_session` (session = `None`) nhưng KHÔNG monkeypatch `SqlAlchemyAuditEventRepository`, nên `append` chạm session `None`. Test này thuộc phạm vi phase khác (vision tree capacity) và phase 12 không được sửa.

Các file còn lại trong bộ 5 đều PASS: `test_dashboard_route_contracts.py`, `test_vision_agent_task_assessment.py`, `test_vision_policy_routes.py`, và `test_vision_tree_capacity.py` ngoài đúng test này (bộ 5 gồm 103 test, 102 pass).

Môi trường: lần chạy đầu không có `CODEX_BRIDGE_ENABLED=false` thì 2 file (`test_dashboard_route_contracts.py`, `test_vision_policy_routes.py`) lỗi khi collection, vì `main.py` gọi `Settings()` và `.env` ở repo bật codex bridge nhưng thiếu tenant/ID (`config.py:180`). Không đụng `.env`; chỉ đặt biến môi trường cho lệnh pytest. Đây là lỗi cấu hình cục bộ, không do phase này.

Chưa xác minh được đề xuất sửa test kia bằng bản copy ngoài repo (copy trong scratchpad lỗi collection vì lý do không liên quan).

Hgraph:
```
hgraph check   →  ✔ Không có vấn đề.   (CHECK_RC=0)

hgraph check --changed  →  ✖ [uncovered-changed] ... (CHANGED_RC=1)
  danh sách 22 file đều có tiền tố auto-at-ui/ và là thay đổi chưa commit từ phase trước
  (false positive đã biết; routes/generation.py ĐÃ thuộc vision-exploration theo `hgraph which`)
  tests/test_generation_policy_audit.py KHÔNG nằm trong danh sách.
```
`hgraph sync vision-exploration` (không `--apply`) báo drift lớn từ các phase khác (4 file không còn dính, 158 file ngoài gọi vào). Không áp dụng `--apply` vì sẽ đổi graph của phase khác.

## ESCALATE
- lý do: tiêu chí xong 4 (test hiện có phải qua) bị chặn. `tests/test_vision_tree_capacity.py::test_project_policy_capacity_http_round_trip_and_enforcement` fail do test đó không patch repository audit. Sửa cần đổi file test ngoài phạm vi phase 12, nên tôi không tự làm.
- đã tìm được: `tests/test_vision_tree_capacity.py` (dòng monkeypatch `SqlAlchemyGenerationRepository`, khoảng dòng 60-65); `apps/control-plane/api/v1/routes/generation.py:186`; `infrastructure/persistence/repositories.py:760`.
- đề xuất: chuyển cho be-developer. Thêm đúng một dòng sau `monkeypatch.setattr(generation, "SqlAlchemyGenerationRepository", Repository)` trong `test_project_policy_capacity_http_round_trip_and_enforcement`:
  `monkeypatch.setattr(generation, "SqlAlchemyAuditEventRepository", lambda _session: SimpleNamespace(append=lambda event: None))`
  Đây là đề xuất chưa được chạy kiểm chứng.

## Impact inventory
### Database
Không đụng. Không migration, không backfill, không đổi schema (`audit_events` giữ nguyên). Lượng dòng bị ảnh hưởng: 0. Event mới chỉ ghi thêm 1 dòng `audit_events` cho mỗi lần PUT thành công.

### File & contract
- Sửa: `apps/control-plane/api/v1/routes/generation.py` (hàm `set_policy`, import `AuditEvent`). Không đổi chữ ký route, `PolicyRequest`, `PolicyResponse`.
- Mới: `tests/test_generation_policy_audit.py`.
- Sửa: `docs/graphs/vision-exploration.md` (qua `hgraph add`).
- Caller của `set_policy` route: không đổi (route không có caller Python). Repository `set_policy` không đổi.
- Test đang phủ vùng này: `test_dashboard_route_contracts.py`, `test_vision_tree_capacity.py` (FAIL, xem ESCALATE), `test_vision_agent_task_assessment.py`, `test_vision_policy_routes.py`. Chưa có test nào kiểm tra audit trước phase này.

## Rủi ro đã nêu trong plan (chấp nhận, không đổi)
- Bản ghi policy cũ không có audit trước phase này; không backfill.
- `correlation_id` mới mỗi lần gọi, không nối được với request khác.

## Không làm
- Không commit, không chạy migration, không sửa `.env`, không sửa `routes/vision.py`, không sửa repository, không sửa `tests/test_vision_tree_capacity.py`.
- Không dừng tiến trình nào (không mở server/docker).

## GRAPH_UPDATE
- graph đã cập nhật: vision-exploration
- file mới đã đưa vào graph: tests/test_generation_policy_audit.py
- hgraph check --changed: xem mục Hgraph ở trên (exit 1, false positive tiền tố auto-at-ui/, file mới không nằm trong danh sách)

## Việc cần người điều phối quyết
1. Duyệt đưa một dòng monkeypatch vào `tests/test_vision_tree_capacity.py` (đề xuất ở ESCALATE), hoặc giao owner của file đó sửa.
2. Kiểm tra `.env` ở repo root có `CODEX_BRIDGE_ENABLED=true` nhưng thiếu tenant/ID không (người dùng tự xử lý, không phải phase này).
