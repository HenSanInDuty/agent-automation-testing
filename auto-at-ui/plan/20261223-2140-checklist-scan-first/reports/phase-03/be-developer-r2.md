STATUS: DONE

Phase 3 fix r2 (be-developer-r2). Fixes the one BLOCKING item from leader-r1.md: `target_of` had an unused `code` parameter.

CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn qua hook); docs/code-standards.md là chỉ mục trỏ tới AGENTS.md (không có docs/api-conventions.md)
- graphs: checklist-upload (docs/graphs/checklist-upload.md)
- blast radius: 1 file phụ thuộc (tests/test_checklist_map.py), đã sửa cùng lúc

IMPACT INVENTORY
- Database: không đụng
- File sửa:
  - apps/control-plane/application/checklist_map.py: bỏ tham số `code` khỏi `target_of`; sửa 2 chỗ gọi (`_expanded`, `_element_entry`); bỏ `or ""` ở chỗ gọi trong `_element_entry` (chỉ phục vụ tham số đã bỏ). `_match(target.element or "", ...)` giữ nguyên vì vẫn cần kiểu `str`.
  - tests/test_checklist_map.py: 1 dòng gọi `target_of(code, ...)` ở test `test_the_element_kinds_other_than_role_find_by_their_own_field` (L174) đổi thành `target_of(page.elements[code])`. Ngoài danh sách của leader: nếu không sửa, test này vỡ với TypeError. Đây là hệ quả bắt buộc của việc đổi chữ ký, không đổi hành vi.
- Caller đã kiểm bằng grep: `grep -rn target_of --include=*.py` cho ra đúng 3 chỗ trong checklist_map.py + 1 trong test (kể cả `test_checklist_analysis_contract.py`, nhưng đó chỉ là tên test, không gọi hàm).
- Public contract: không đổi (`target_of` không được export qua contracts hay API).
- Hành vi: không đổi. `target_of` chỉ đọc `element.within`, `element.kind`, `element.role`, `element.name`; `code` không hề được dùng.

DIFF
- `def target_of(code: str, element: MapElement) -> TargetRef:` → `def target_of(element: MapElement) -> TargetRef:`
- `return target_of(target.element, element).model_copy(...)` → `return target_of(element).model_copy(...)`
- `or not _same_target(target, target_of(target.element or "", element))` → `or not _same_target(target, target_of(element))`
- test: `target_of(code, page.elements[code])` → `target_of(page.elements[code])`

CHECKS (output thật)

1. `CODEX_BRIDGE_ENABLED=false timeout 540 uv run pytest --basetemp=C:/Users/hen/AppData/Local/Temp/p3fix tests/test_checklist_map.py tests/test_checklist_analysis_contract.py -q`
   - Lưu ý: có thêm biến môi trường `CODEX_BRIDGE_ENABLED=false` đứng trước lệnh (leader r1 cũng dùng cách này). Lệnh gốc trong prompt không có biến này.
```
........................................................................ [ 25%]
........................................................................ [ 50%]
........................................................................ [ 75%]
.......................................................................  [100%]
287 passed in 1.49s
EXIT=0
```

2. `timeout 540 uv run ruff check apps/control-plane/application/checklist_map.py`
```
All checks passed!
EXIT=0
```

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không có
- hgraph check --changed: không chạy trong lượt này (không đổi cấu trúc file/import; lệnh này cho false positive với file đã sửa chưa commit theo ghi chú trong memory, nên không dùng làm bằng chứng)

KHÔNG LÀM
- Không commit, stash, checkout, reset. Không đụng file ngoài hai file trên.
- Không sửa OPTIONAL của leader-r1 (MapElement.name/.text, dòng dynamic test).
