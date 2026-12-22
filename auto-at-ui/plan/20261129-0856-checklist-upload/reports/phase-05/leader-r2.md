STATUS: PASS

# Leader review phase 5 (r2, chỉ delta)

VERDICT: PASS

## BLOCKING của r1: đã sửa đúng
- docs/adr/049-checklist-driven-testing.md mục 3 (dòng 64-76): đã ghi "làm ở phase 5, theo quyết định user 2026-11-29", nêu hằng `CHECKLIST_RESOLVE_PURPOSE`, `CHECKLIST_SCORE_PURPOSE`, `MODEL_FREE_PURPOSES`, tham số tuỳ chọn `test_cases`, Protocol `TestCaseLookup`, hai caller và test. Khớp code: application/runs.py:31-45 (hằng, Protocol, `_is_model_free`), runs.py:216 và 279 (tham số cuối, mặc định None), infrastructure/workflows/temporal.py:110-120 (truyền `SqlAlchemyCatalogRepository(session)` cho cả triage và báo cáo), api/v1/routes/runs.py:879-882 (triage).
- Mục "Chi tiết dựng spec" (dòng 97-102): lý do spec resolve không ném giờ là "đo, không phán quyết; ném sẽ mất annotation", và "run resolve không sinh triage hay báo cáo (mục 3)". Câu cũ "kích triage trước khi phase 6 chặn" đã bỏ.
- Mục "Hệ quả" (dòng 119-120): thay bằng "Phase 6 dùng `CHECKLIST_SCORE_PURPOSE` từ `application.runs`, không thêm điều kiện riêng". Mục "Không làm" thêm triage/báo cáo bằng model. Khớp dòng 108 của plan.md ("Phase 6 không làm lại phần này").
- Mục 1 dòng 29-31 vẫn ghi `checklist_score` là phase 6: đúng (run chấm điểm là phase 6, chỉ điều kiện bỏ triage được kéo lên).

## Bản sửa có gây sai mới không
Không. Chỉ đổi tài liệu (ADR chưa track), không đụng code. Không file ngoài phạm vi; temporal.py và routes/runs.py đã nằm trong ngoại lệ plan.md.

## OPTIONAL (không chặn)
- ADR dòng 75 chỉ nêu hai caller `temporal.py` và `routes/runs.py`; `infrastructure/workflows/temporal_worker.py:106` cũng truyền `test_cases=` (cho ReportingEventProcessor, file đã sửa trước đó trong working tree). Nếu đó là đường production thứ ba thì thêm vào dòng 75 cho đủ; không ảnh hưởng đúng đắn.

## EVIDENCE
- Đọc nguyên văn ADR-049 hiện tại, plan.md dòng 108, leader-r1.md; Grep code các hằng/tham số/caller như trên (không chạy lại test vì không đổi code; kết quả test r1 giữ nguyên).
