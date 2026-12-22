---
phase: 7
title: "Xuất xlsx đã điền"
status: completed
priority: P2
owner: be-developer
qa: required
dependencies: [6]
---
## Mục tiêu
Trả về bản sao file gốc với cột kết quả desktop và mobile đã điền theo `checklist_results`; mọi phần khác giữ nguyên.
File csv xuất lại dạng csv. Phủ acceptance 8.

## Database Impact
Không đụng (chỉ đọc). Ghi audit `checklist.exported`.

## File liên quan
Tạo:
- `apps/control-plane/application/checklist_export.py`
- `apps/control-plane/api/v1/routes/checklist_export.py`
- `tests/test_checklist_export.py`
Sửa:
- `apps/control-plane/api/v1/router.py`, `api/v1/dependencies/checklists.py`,
  `infrastructure/persistence/checklist_repository.py` — thêm phần của phase.

## Luồng dữ liệu của phase này
`GET /checklists/{id}/export.xlsx` → `READ` → lấy approval `approved` mới nhất khớp `plan_hash` hiện tại; không có →
409 `no_results` → gọi `project_results` (phase 6) để kết quả mới nhất → đọc file gốc (`read_checklist_source`; sha256
lệch hoặc file đã xoá → 409 `source_deleted`) → tra đường dẫn XML của sheet qua `workbook.xml.rels` → với mỗi dòng kiểm
và mỗi cột kết quả theo `column_map`: thay ruột ô `<c r="F12" …>…</c>` bằng `t="inlineStr"` + `<is><t>…</t></is>`, giữ
nguyên thuộc tính `s` → đóng gói zip mới: mọi entry khác chép nguyên bytes sau giải nén, giữ thứ tự entry → trả file
với tên `<tên gốc>-ket-qua.xlsx`.

Chuỗi theo trạng thái: `pass` → `Đạt`; `fail` → `Không có/Sai`; `manual`, `agent_advisory` → `Cần kiểm tay`; `error` →
`Lỗi chạy`; `not_run` và dòng kiểm chưa có hàng kết quả → `Chưa chạy`; `na` → `Không áp dụng`. Mọi dòng kiểm đều được
ghi; giá trị gốc ở hai cột kết quả bị thay (file mẫu có sẵn "Không có/Sai" ở cả 196 dòng, giữ nguyên sẽ đọc như không
đạt). Chỉ sáu chuỗi cố định này được ghi; không chữ nào của model hay của trang vào file.

## Convention áp dụng
`AGENTS.md` mục "Code organization rules" (route chỉ gọi use case). Stdlib: `zipfile`; **không dùng `ElementTree` để
ghi** (đổi tiền tố namespace, Excel báo hỏng); vá ở mức chuỗi bằng regex neo theo `r="<ô>"`.

## Graph liên quan
Đọc trước: `hgraph brief apps/control-plane/application/checklist_xlsx.py` (phần đọc, của phase 1; chỉ import, không
sửa). Sau phase: `hgraph check --changed`.

## Các bước thực hiện
1. Hàm vá một sheet trong một lượt duyệt: ô tồn tại dạng `t="s"`; ô tự đóng `<c r="G9" s="13"/>`; ô không tồn tại (chèn
   đúng thứ tự cột trong `<row>`); hàng không tồn tại (không tạo hàng: bỏ qua, ghi cảnh báo trong response header và
   audit); ô kết quả có `<f>` (không ghi đè: bỏ qua, ghi cảnh báo).
2. Thoát XML cho chuỗi ghi vào; thêm `xml:space="preserve"` khi cần.
3. Đóng gói lại; giữ `[Content_Types].xml` đầu tiên.
4. csv: ghi bằng `csv`; ô bắt đầu bằng `=`, `+`, `-`, `@` được thêm `'` ở đầu.
5. Mở bản xuất của file thật bằng LibreOffice hoặc Excel; ghi vào báo cáo: phần mềm, phiên bản, có báo sửa lỗi không,
   tên người kiểm. Nếu máy có LibreOffice headless: chạy `--convert-to csv` và ghi kết quả.
6. Test, `ruff`.

## Unit test phải viết
- Entry: cùng danh sách và thứ tự; mọi entry khác XML của sheet đích có bytes giải nén bằng bản gốc.
- Sheet đích: sau khi loại các `<c>` ở hai cột kết quả của dòng kiểm khỏi cả hai bản, phần còn lại giống byte (bao gồm
  `<cols>`, `<mergeCells>`, `<dimension>`, thuộc tính `<row>`).
- XML parse được; trong mỗi hàng, `r` của ô tăng dần theo cột.
- Bảy trạng thái (kể cả chưa có hàng kết quả) ra đúng sáu chuỗi; không chuỗi nào khác xuất hiện ở hai cột kết quả.
- Thuộc tính `s` của ô giữ nguyên; `sharedStrings.xml` không đổi.
- Ô tự đóng, ô thiếu, ô có công thức (không ghi đè), regex không khớp nhầm `AF12` với `F12`.
- Bản xuất đọc lại được bằng parser phase 1 và ra cùng số dòng. Dùng `tests/checklist_workbook.py`.
- csv: chống công thức.
- Route: thiếu quyền → 404; chưa có approval → 409 `no_results`; file gốc đã xoá hoặc sha256 lệch → 409 `source_deleted`.
- Dòng `agent_advisory` ra `Cần kiểm tay` (không bao giờ `Đạt`).

## Tiêu chí xong (checklist)
- [ ] Acceptance 8 đạt bằng test; kết quả mở file thật có trong báo cáo.
- [ ] Không dependency mới.
- [ ] `ruff` không thêm lỗi; test của phase xanh.

## Rủi ro & tín hiệu nhận biết hỏng
- Excel báo "We found a problem with some content": gần như chắc do thứ tự ô trong hàng hoặc namespace; so XML trước / sau.
- Sheet 600 KB: vá bằng một lượt duyệt, không thay chuỗi lặp lại 400 lần trên cả file.
- Người dùng mất ghi chú đã gõ ở cột kết quả: hành vi đã nêu ở trên; dashboard phải nói rõ trước khi tải (phase 8).
