STATUS: DONE

# be-developer-junior r2 (phase 5): sửa ADR-049 theo BLOCKING của leader-r1

CONTEXT_CHECK
- conventions: AGENTS.md (quy tắc tổ chức code và checklist trước khi làm). Không có docs/api-conventions.md. Việc này chỉ sửa tài liệu ADR, không đụng code.
- graphs: không graph nào phủ docs/adr/049-checklist-driven-testing.md (hgraph brief: "chưa thuộc graph nào").
- blast radius: 0 file phụ thuộc (hgraph brief, mục 4). Không đổi chữ ký, contract, DB hay code.

## Việc đã làm

Sửa ba chỗ trong `docs/adr/049-checklist-driven-testing.md` còn nói điều kiện bỏ triage/báo cáo là việc của phase 6. Mục 1, 2, 4 và phần "Không làm" không đổi.

1. Mục 3: bỏ "điều kiện thêm ở `application/runs.py` trong phase 6", thay bằng "làm ở phase 5, theo quyết định user 2026-11-29". Thêm đoạn "Cách làm": vị trí hằng `CHECKLIST_RESOLVE_PURPOSE`, `CHECKLIST_SCORE_PURPOSE`, `MODEL_FREE_PURPOSES` ở `application/runs.py`; tham số tuỳ chọn `test_cases` và cách tra test case qua `TestCaseLookup`; hai caller production `infrastructure/workflows/temporal.py` và `api/v1/routes/runs.py`; test `tests/test_run_use_cases.py::test_checklist_runs_never_queue_triage_or_report`.
2. Chi tiết dựng spec: bỏ "kích triage trước khi phase 6 chặn". Nay ghi: test fail chỉ làm run `failed`; run resolve không sinh triage hay báo cáo (mục 3). Lý do spec resolve không ném giữ lại (nó đo, không phán quyết; ném sẽ bỏ qua annotation và mất count).
3. Hệ quả: bỏ "Phase 6 phải thêm điều kiện bỏ qua triage/báo cáo ... event báo cáo trong outbox". Thay bằng: run của checklist không sinh triage/báo cáo (mục 3, làm ở phase 5); phase 6 dùng `CHECKLIST_SCORE_PURPOSE` từ `application.runs`, không thêm điều kiện riêng.

Grep lại cả file: `phase 6` còn lại ở dòng 31 và 33 chỉ nói về run chấm điểm và người duyệt (không liên quan triage/báo cáo), giữ nguyên. Không còn "kích triage", "điều kiện thêm", "phase 6 chặn" hay "phase 6 phải thêm".

## Diff của ADR

File `docs/adr/049-checklist-driven-testing.md` chưa được git track nên `git diff` không hiển thị. Diff so với bản trước khi sửa (backup trong scratchpad, bỏ qua không có gì khác ngoài ba hunk dưới):

```
67c67
< `RequestFailureTriage` và `RequestRunReport` (user chốt; điều kiện thêm ở `application/runs.py` trong phase 6). Lý do:
---
> `RequestFailureTriage` và `RequestRunReport` (làm ở phase 5, theo quyết định user 2026-11-29). Lý do:
70a71,77
> Cách làm: hằng `CHECKLIST_RESOLVE_PURPOSE`, `CHECKLIST_SCORE_PURPOSE` và tập `MODEL_FREE_PURPOSES` nằm ở
> `application/runs.py`. `RequestFailureTriage` và `RequestRunReport` nhận thêm tham số tuỳ chọn `test_cases` (cuối danh
> sách, mặc định `None` là hành vi cũ). Khi có, use case tra test case theo `(tenant_id, test_case_id)` qua Protocol
> `TestCaseLookup`; nếu `specification["purpose"]` thuộc `MODEL_FREE_PURPOSES` thì return sớm, không outbox, không audit,
> không activity. Hai caller production `infrastructure/workflows/temporal.py` và `api/v1/routes/runs.py` truyền
> `SqlAlchemyCatalogRepository(session)`. Test: `tests/test_run_use_cases.py::test_checklist_runs_never_queue_triage_or_report`.
> 
93,94c100,102
<   mà không đổi worker. Spec resolve **không ném** khi `count` khác 1: nó đo, không phán quyết; test fail sẽ làm run
<   `failed` và kích triage trước khi phase 6 chặn.
---
>   mà không đổi worker. Spec resolve **không ném** khi `count` khác 1: nó đo, không phán quyết, và ném sẽ bỏ qua
>   annotation (đẩy sau lệnh đếm) làm mất count. Test fail chỉ làm run `failed`; run resolve không sinh triage hay báo
>   cáo (mục 3).
111,112c119,120
< - Phase 6 phải thêm điều kiện bỏ qua triage/báo cáo trước khi có stack chạy run resolve với báo cáo bật; tới lúc đó mỗi
<   run resolve để lại một event báo cáo trong outbox.
---
> - Run của checklist không sinh triage và báo cáo model (mục 3, làm ở phase 5). Phase 6 dùng `CHECKLIST_SCORE_PURPOSE`
>   từ `application.runs` cho run chấm điểm, không thêm điều kiện riêng.
```

## Kiểm tra

- Line ending: file không có byte CR (LF, UTF-8). Đúng yêu cầu "Lưu LF, UTF-8".
- Không đổi code, không đổi test, không đổi DB.
- Không chạy pytest: thay đổi chỉ là tài liệu.

## GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không có.
- hgraph check --changed: exit 1, chỉ có `[uncovered-changed]` (file vừa đổi chưa thuộc graph nào, gồm file checklist đang chờ graph ở phase 11 và file đã có từ các phase trước). Không có drift hay stale-file. Output đầy đủ ở `C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\hgraph-check.txt`. Lỗi này có sẵn trước phase này, không do sửa ADR gây ra.

## Còn lại
- Không có. Leader-r1 mục BLOCKING đã được xử lý đủ ba điểm.
