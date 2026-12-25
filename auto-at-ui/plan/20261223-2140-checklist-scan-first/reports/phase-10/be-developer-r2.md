STATUS: DONE

CONTEXT_CHECK
- conventions: sửa hẹp một hàm, bám pattern sẵn có trong checklist_map.py (không đọc lại docs/api-conventions.md trong vòng sửa này)
- graphs: checklist-upload (đã phủ file; không thêm/xoá file)
- blast radius: _match chỉ có một caller (_element_entry, cùng file); page-map route/analysis.py:283 dùng crop đã lưu (không đổi)

## Sửa
- `apps/control-plane/application/checklist_map.py`: `_match(code, element, view, run_id)` ghi `crop = {"run_id": page_map.run_id, "artifact_id": ...}` (hoặc None). `_element_entry` truyền `page_map.run_id`. Bản đồ lưu (`Crop` trong `PageMap`, dòng 314-316) giữ nguyên chỉ `artifact_id`: run_id đã nằm ở `PageMap.run_id`, nên route page-map và hợp đồng quét không đổi.
- Test: `tests/test_checklist_map.py` (crop == `{"run_id": "run-1", "artifact_id": ...}` cho cả desktop và mobile), `tests/test_checklist_analysis_routes.py` hai chỗ (run_id = run quét của ảnh: `scan_run`, `new.id`).

## Kết quả thật
- ruff check (3 file): `All checks passed!`
- pytest tests/test_checklist_map.py tests/test_checklist_analysis_routes.py: `150 passed, 4 warnings in 276.68s`
- `hgraph check`: exit 0, "Không có vấn đề". `hgraph check --changed`: exit 1, chỉ `uncovered-changed` cho file đã theo dõi chưa commit (dương tính giả đã biết; không file nào của tôi bị liệt kê, `checklist_map.py` không nằm trong danh sách). Không đạt đúng "exit 0" của `--changed` vì lý do đó.
- Build lần lượt control-plane, job-worker, claude-bridge: cả ba rc=0 (`build-r2-*.out`). `up -d --wait` rc=0, cả ba Healthy; `GET localhost:7000/healthz` = 200.

## Checklist đã lưu có tài liệu cũ thiếu run_id
Tài liệu "đã tìm" (`row.resolve`) được ghi lúc phân tích xong, nên các dòng đã lưu trước bản sửa này vẫn thiếu `run_id` trong `crop`. Cách lấy lại, không sửa tay DB: bấm "Plan again" (POST analysis mới, tốn một lần gọi Claude) hoặc duyệt lại để `resolve from map` chạy lại; dòng người đã sửa tay không bị đụng theo thiết kế. Checklist lập từ bản đồ đã có thì cần phân tích lại vì tài liệu chỉ sinh trong luồng đó. Tôi không chạy việc này (cần user đồng ý, tốn Claude).

## Chưa làm / ghi chú
- Không đổi dashboard, evidence.py, runs.py (bug 1 để user quyết).
- Không commit, không chạm mongchiton.vn, không mở localhost:3000.

GRAPH_UPDATE
- graph đã cập nhật: không cần, không thêm/xoá file, không đổi import
- file mới: không
- hgraph check: exit 0; `--changed`: exit 1 (dương tính giả như trên)
