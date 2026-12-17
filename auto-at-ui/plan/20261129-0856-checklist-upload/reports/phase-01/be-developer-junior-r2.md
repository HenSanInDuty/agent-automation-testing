STATUS: DONE

# Phase 1 — vòng r2 (be-developer-junior): sửa hai test ghim cứng alembic head

CONTEXT_CHECK: ok
- conventions: `AGENTS.md` (Code organization rules, Required checks) và `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md). Repo không có `docs/api-conventions.md`. Đã đọc nguyên văn.
- graphs: `hgraph brief` trỏ `tests/test_vision_handoff_repository.py` thuộc graph `vision-exploration`. `tests/test_vision_migration_compatibility.py` và `migrations/versions/d1f3a5c7e9b2_add_checklist_tables.py` chưa thuộc graph nào (đã biết từ r1, graph checklist-upload lập ở phase 11). Không chạm code sản phẩm nên không cần cập nhật graph.
- blast radius: hgraph báo 0 file phụ thuộc depth 2 (sửa test không ảnh hưởng caller nào).

Không có CONVENTION_ISSUE, không có ASK_PM, không có NEEDS_PERMISSION.

## Nguyên nhân

- `tests/test_vision_handoff_repository.py:204` chạy `command.upgrade(alembic, "head")`. Sau khi migration `d1f3a5c7e9b2` (phase 1) có mặt, head là `d1f3a5c7e9b2`.
- `tests/test_vision_handoff_repository.py:214` (cũ) assert `version_num == "c8d0e2f4a6b8"`. Đây là giả định head cứng, không phải ý định dựng trạng thái legacy: test đã nâng lên head, nên assert phải so với head thật.
- `tests/test_vision_migration_compatibility.py::test_upgraded_legacy_session_is_readable_without_invented_operations` gọi lại đúng hàm trên qua import `test_additive_migration_preserves_legacy_rows_and_defaults`, nên đỏ cùng lý do. Test này không có assert head riêng, nên **không cần sửa file này**.
- Mốc `c8d0e2f4a6b8` ở `:172` (`command.upgrade(alembic, "f8a9b0c1d2e3")`) là mốc legacy thật, giữ nguyên. Lệnh `command.upgrade(alembic, "head")` ở `:204` giữ nguyên.

## Thay đổi (chỉ một file)

Chỉ sửa `tests/test_vision_handoff_repository.py`. Không sửa code sản phẩm, migration, hay file khác.

`git diff -- tests/test_vision_handoff_repository.py tests/test_vision_migration_compatibility.py` (thật):

```diff
diff --git a/auto-at-ui/tests/test_vision_handoff_repository.py b/auto-at-ui/tests/test_vision_handoff_repository.py
index 346e3d5..c7ed0e1 100644
--- a/auto-at-ui/tests/test_vision_handoff_repository.py
+++ b/auto-at-ui/tests/test_vision_handoff_repository.py
@@ -5,6 +5,7 @@ import config
 import pytest
 from alembic import command
 from alembic.config import Config
+from alembic.script import ScriptDirectory
 from auto_at.contracts.generation import VisionPlanningSource, vision_generation_key
 from auto_at.contracts.vision import VisualHandoffBranch, VisualHandoffStep
 from infrastructure.persistence.models import (
@@ -211,7 +212,8 @@ def test_additive_migration_preserves_legacy_rows_and_defaults(disposable_databa
         assert legacy.fencing_token == 0 and legacy.next_operation_sequence == 1
         assert legacy.lease_owner is None and legacy.lease_expires_at is None
         assert reader.get(GenerationRequestModel, request_id).vision_handoff_id is None
-        assert reader.scalar(text("SELECT version_num FROM alembic_version")) == "c8d0e2f4a6b8"
+        head = ScriptDirectory.from_config(alembic).get_current_head()
+        assert reader.scalar(text("SELECT version_num FROM alembic_version")) == head
         assert legacy.model_input_policy is None
     assert {
         "visual_operations",
```

`tests/test_vision_migration_compatibility.py`: không đổi (`git diff --stat` rỗng). Test đỏ được sửa qua hàm import nó.

## Output thật

Container PostgreSQL tạm `jr-p1-pg` publish `127.0.0.1:55763` (cổng 55437 nằm trong dải loại trừ của Windows). Plugin pytest ngoài repo `C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\dbplugin.py` đổi URL fixture sang `DISPOSABLE_PG_PORT=55763`. Repo không bị sửa cho việc này.

Hai test đích:
```
PYTHONPATH=<scratchpad> DISPOSABLE_PG_PORT=55763 CODEX_BRIDGE_ENABLED=false uv run pytest \
  tests/test_vision_handoff_repository.py::test_additive_migration_preserves_legacy_rows_and_defaults \
  "tests/test_vision_migration_compatibility.py::test_upgraded_legacy_session_is_readable_without_invented_operations" \
  --basetemp=.pytest-artifacts/tmp-jr-r2 -p no:cacheprovider -p dbplugin -q
..                                                                       [100%]
2 passed, 8 warnings in 7.82s
```

Chạy gộp `tests/test_checklist_*.py` cùng hai file vision:
```
PYTHONPATH=<scratchpad> DISPOSABLE_PG_PORT=55763 CODEX_BRIDGE_ENABLED=false uv run pytest \
  tests/test_checklist_*.py tests/test_vision_handoff_repository.py tests/test_vision_migration_compatibility.py \
  --basetemp=.pytest-artifacts/tmp-jr-r2c -p no:cacheprovider -p dbplugin -q
134 passed, 1 skipped, 11 warnings in 75.21s (0:01:15)     (rc=0)
SKIPPED [1] tests\test_checklist_xlsx.py:430: CHECKLIST_SAMPLE_XLSX is not set
```
Ca skip là ca file thật đã biết từ r1: không có file `CHECKLIST_SAMPLE_XLSX`. Không có ca DB-backed nào bị skip vì thiếu cổng.

`uv run ruff check` hai file đã xét:
```
All checks passed!   (rc=0)
```

## Dọn dẹp

- `docker rm -f jr-p1-pg` đã chạy; `docker ps -a --filter name=jr-p1-pg` → 0 dòng.
- Không có tiến trình nền nào bị mở.
- Thư mục `.pytest-artifacts/` (đã gitignore) có artifact `tmp-jr-r2*` và `jr-r2-run.txt`; giữ lại làm bằng chứng.
- Không git stash/checkout/reset/commit. `git status` của hai file: chỉ `M tests/test_vision_handoff_repository.py`.

## Hệ quả và việc còn lại (ngoài phạm vi r2)

- `hgraph check --changed` vẫn exit 1 (`uncovered-changed`, xem GRAPH_UPDATE): không phải do r2, chờ quyết định lập graph `checklist-upload`.
- `uv run pytest` toàn repo chưa chạy lại (ngoài phạm vi; r1 đã ghi chú mất >40 phút). Các fail có sẵn trong qa-r1 (`test_qa_p3_page_text_snapshot.py` x4, `test_qa_r8_agent_evidence.py:370`, `test_gehihi_manifest_provenance`, `test_vision_page_batch.py` treo) không thuộc phạm vi r2 và không được động vào.
- Ruff toàn repo còn 11 lỗi có sẵn từ r1 (benchmark/run.py và file survey chưa commit); không liên quan đến hai file đã sửa.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không.
- hgraph check --changed: exit 1, output thật:
```
✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào
  (20 file: 13 file mới/đổi của phase 1 + tests/test_vision_handoff_repository.py + tests/test_checklist_phase1_qa.py, tests/test_checklist_routes.py, tests/test_checklist_upload.py, tests/test_checklist_xlsx.py, tests/checklist_workbook.py, plan/.../survey/input/dump_xlsx.py)
```
Đây không phải lỗi do vòng r2 gây ra: cùng lỗi đã có ở r1 (`uncovered-changed` cho file mới chưa có graph, đúng kế hoạch graph `checklist-upload` lập ở phase 11). `tests/test_vision_handoff_repository.py` đã thuộc graph `vision-exploration` theo `hgraph brief`; báo "uncovered" ở đây là false positive đã biết với file tracked chưa commit. Không chạy `hgraph add` vì r2 không được đụng graph ngoài phạm vi; cần user/leader quyết định lập graph `checklist-upload` ở phase 11 hoặc xử lý sớm hơn.
