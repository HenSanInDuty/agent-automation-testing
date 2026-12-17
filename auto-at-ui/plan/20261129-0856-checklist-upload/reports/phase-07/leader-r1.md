STATUS: PASS

# Leader review phase 7, vòng r1

CONVENTION: `AGENTS.md` (Code organization: route chỉ gọi use case), `docs/code-standards.md` (chỉ mục) — khớp. Route `checklist_export.py` chỉ map lỗi và gọi `ChecklistExports.export`. Ràng buộc stdlib/không ElementTree để ghi của phase: khớp.
GRAPH: `hgraph check` = "Không có vấn đề"; `hgraph check --changed` chỉ còn `[uncovered-changed]` (gồm 2 file mới của phase; graph lập ở phase 11, chấp nhận). File mới đã vào graph: không (đã biết, phase 11).

## BLOCKING
Không có.

## Đối chiếu yêu cầu
- Parser: vá bằng regex trên chuỗi, không ElementTree, không mở entity, không tính công thức (`application/checklist_export.py:46-52,101-137`).
- Zip bomb: `export_xlsx` gọi lại `open_source` (kiểm số entry, tổng `file_size`, ratio) rồi đọc từng entry với trần `max_uncompressed_bytes + 1` (`:156-160`). `ZipExtFile` bị giới hạn bởi `file_size` khai báo nên header nói dối không vượt được tổng đã kiểm. Đạt. Không có test riêng cho bom ở đường xuất (optional).
- Thoát XML: `escape()` ở `_cell` (`:78`); `xml:space` không cần vì sáu chuỗi cố định không có khoảng trắng đầu/cuối. Chấp nhận, đúng ý "khi cần".
- Thứ tự cột: chèn trước ô có cột lớn hơn đầu tiên, nếu không thì sau ô cuối; hai chèn cùng vị trí sắp (start, cột) đảo ngược nên desktop đứng trước mobile (`:111-129`). `_split_ref` từ phase 1 nên `AF12` khác `F12`. Có test.
- Ô có `<f>`: bỏ qua, cảnh báo `formula_cell:` (`:118-120`). Hàng thiếu: `row_missing:` không tạo hàng (`:150`). `s` giữ (chỉ bỏ `t`, thêm `t="inlineStr"` cuối). Entry: `ZipInfo` mới giữ tên, thứ tự, `date_time`, `compress_type`, `external_attr`; byte entry khác giữ nguyên (test).
- Quyền/lỗi: `results()` kiểm `READ` (404), 409 `no_results` khi chưa approval (`checklist_execution.py:443-449`); `source_deleted` khi upload xoá/sha-size lệch (`checklist_export.py:228-236`); route map 404/409/422/503.
- csv: `_csv_safe` áp mọi ô (`:196`). Hợp lý: ô gốc do người dùng kiểm soát và được chép lại vào bản xuất, nên chỉ chống hai cột kết quả là không đủ. Chi phí: ô gốc kiểu `- mục` hoặc `@tên` bị thêm `'` trong bản xuất; số thuần giữ. Phase 4 ghi "ô bắt đầu bằng = + - @" không giới hạn cột, nên khớp phase. Không bao gồm tab/CR đầu ô (phase không yêu cầu) — optional.
- Quyết định "sửa dòng sau duyệt → 409 `no_results`" (`:225-226`): khớp chữ của phase ("approval khớp plan_hash hiện tại; không có → 409 no_results") và test `test_an_outsider_is_told_404_and_a_changed_plan_...`. Không cần user quyết; nếu PM sau này muốn vẫn cho tải kết quả cũ thì đổi một dòng như dev ghi. Không có NEEDS_USER_INPUT.
- Namespace prefix (`<x:row>`): regex không thấy hàng, mọi hàng báo `row_missing`, file trả về không đổi (hai cột vẫn mang chữ gốc, ví dụ "Không có/Sai" ở 196 dòng) nhưng có cảnh báo ở header và audit. Chấp nhận, không chặn: Excel/LibreOffice không ghi kiểu này, phase chỉ yêu cầu "hàng không tồn tại thì cảnh báo", và dev đã khai ở mục giới hạn. Optional: nếu không hàng nào khớp thì trả 422 thay vì file trông như toàn Sai.
- Nhánh csv qua HTTP chưa có test: ghi chú, không chặn. Hàm `export_csv` có 4 test trực tiếp; nhánh chọn trong use case là một điều kiện `suffix == ".csv" and not data.startswith(b"PK")` (`:243`). Khuyến nghị QA phase 12 phủ một lần.
- Phạm vi file: tạo 3 file đúng danh sách; sửa `router.py` (+include export; các include khác do phase trước) và `dependencies/checklists.py` (+`checklist_exports`). Không sửa `checklist_repository.py` dù phase liệt kê, vì đã đủ hàm; hợp lý, ghi trong báo cáo dev. Không đụng `run.py`/`offline-result.json`.

## Over-engineering (ponytail)
- `application/checklist_export.py:140-143`: shrink: truy cập `source._sheets` private với `noqa: SLF001`. Thay bằng một phương thức công khai trên `XlsxSource` nếu phase 11 có dịp; hiện chấp nhận vì tránh nhân đôi logic `workbook.xml.rels`.
- `:61-62` `column_letters`: có thể dùng helper cột của phase 1 nếu có; nhỏ, không đáng chặn.
- Không có `delete:`/`yagni:`/`stdlib:`/`native:`, không dependency mới.

## OPTIONAL
- Test bom/entry quá lớn ở đường xuất; test prefix namespace; test HTTP csv.
- 422 khi không hàng nào khớp (xem trên).
- Bước 5 (mở bằng Excel/LibreOffice) chưa làm được trên máy: file mẫu `sample-export.xlsx` / `sample-original.xlsx` chờ người mở; việc này thuộc phase 12/QA, không phải lỗi code.

## EVIDENCE
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_checklist_export.py --basetemp=.pytest-artifacts/tmp-ld7 -p no:cacheprovider -q` → `21 passed, 4 skipped, 1 warning in 16.49s` (4 skip là test cần DB; dev báo 25 passed có DB).
- `uv run ruff check` trên 5 file của phase → `All checks passed!`
- `hgraph check` → không có vấn đề; `hgraph check --changed` → chỉ `uncovered-changed` (file checklist), không drift/stale.
