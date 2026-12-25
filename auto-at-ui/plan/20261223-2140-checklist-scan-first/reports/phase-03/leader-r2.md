STATUS: PASS
(Phiên chính chép từ hand-back của leader r2, vì leader không ghi file.)
- r1 BLOCKING đã sửa: `target_of(element)` ở checklist_map.py:382 không còn tham số `code`; `_expanded` (L396) thêm code bằng model_copy; L443 so qua `_same_target`. Không còn chỗ gọi chữ ký cũ.
- tests/test_checklist_map.py:174 gọi `target_of(page.elements[code])`; test L292 phủ đường dựng lại.
- pytest test_checklist_map.py: 42 passed. ruff check: sạch. `ruff format --check` báo cần format ở cả file không liên quan (đã có từ trước).
