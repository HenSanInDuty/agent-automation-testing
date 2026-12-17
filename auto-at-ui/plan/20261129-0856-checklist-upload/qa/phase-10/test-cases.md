# Phase 10 — test cases (QA r1)

Automation: `tests/test_checklist_phase10_qa.py` (60 ca: 59 pass + 1 xfail strict cho F1), `workers/playwright/src/checklist-phase10-qa.spec.ts` (81 nguồn), kết quả stack ở `oracle-compare.txt`.

| ID | Nhóm | Ca | Mong đợi | Kết quả |
|---|---|---|---|---|
| A4-1 | Acceptance 4 | Nguồn của cả hai loại, resolve + score, desktop + mobile, qua `validate_playwright_test_source` | không ném lỗi | PASS |
| A4-2 | Acceptance 4 | Cùng nguồn qua `assertAllowedGeneratedSource` (worker, 81 file gồm 13 giá trị độc) + kho mẫu 64 file | không ném lỗi, 0 skip | PASS (146 passed) |
| A4-3 | Acceptance 4 | Không `route.continue(` gọi, không `test.skip/fixme/fail/only` ở spec không chứa giá trị độc | không có | PASS |
| A4-4 | Acceptance 4 | Marker ở khu vực / `agent_task` / khoá param thừa của hai loại | không xuất hiện trong source (2 loại x 2 mode x 2 viewport) | PASS |
| A4-5 | Acceptance 4 | Marker ở `url_pattern`, `expect_text`, tên target carousel | xuất hiện đúng 1 lần trong literal JSON; không có trong source resolve của `expect_text` | PASS |
| A4-6 | Biên | 13 giá trị độc (`</script>`, `"; await route.continue(); //`, backtick, `${...}`, xuống dòng, U+2028/9, `\`, tiếng Việt + emoji, các từ bị chặn, `*/`, `}); test.only(`, ký tự điều khiển) vào `expect_text`, `url_pattern`, tên target | qua source check, đọc ngược đúng bằng JSON, không lọt ra ngoài literal | PASS |
| A4-7 | Quan sát | `url_pattern` chứa chữ `route.continue` | nằm trong literal; AST của worker chấp nhận; grep thô sẽ thấy chữ | OBS (ghi báo cáo, không phải lỗi) |
| B-1 | Biên | `interval_ms` 100, 101, 3000, 15000 | chờ `interval + 1500` | PASS |
| B-2 | Biên | `interval_ms` 99, 0, -1, -3000, 15001, 1e9, 2^31, True, False, "3000", "", thiếu | `source_rejected` theo `row_no`, không có lô | PASS |
| B-3 | Biên | `pause_on_hover` False, "true", 1, 0, "", "yes" | không có `hover()`; chỉ `True` thêm hover + lần chờ thứ hai | PASS |
| B-4 | Biên | `state` sai/thiếu; `expect_text`/`url_pattern` 200 và 201 ký tự | `source_rejected` / `value_too_long` ở 201, qua ở 200 | PASS |
| B-5 | Giới hạn lô | 8 carousel 15 s + 6 test nhẹ | mỗi lô: số test <= 4, trường hợp xấu < 60 s, lô có carousel chỉ 1 test | PASS |
| B-6 | Biên | `_entry`: `requests` chuỗi / dict / null / số / phần tử không phải chuỗi / 40 mục / mục 900 ký tự; bản ghi không `requests`; không `count` | bỏ khoá hoặc `[]`; tối đa 20 mục x 300 ký tự; thiếu `requests` giữ 4 khoá; thiếu count = `resolve_missing` | PASS |
| E-1 | Đường lỗi | `network_state` thiếu `url_pattern` ở score | `AUTOAT_TARGET_UNRESOLVED` nằm trước `asserted(` (ra `error`, không `fail`) | PASS |
| E-2 | Đường lỗi | state `loading` | `await gate` chỉ ở loading; `release()` trong `finally` | PASS |
| E-3 | Đường lỗi | Không trạng thái nào gọi server thật | không `route.continue`, `route.abort`; đúng 1 `route.fulfill` | PASS |
| E-4 | Đường lỗi | `resolve.requests` + `count`: có `url_pattern` và thấy request thì 1, ngược lại 0 | khớp | PASS |
| R-1 | Hồi quy | Toàn bộ `tests/test_checklist_*.py` trên postgres tạm | 0 DB skip | 782 pass, 1 fail (`test_checklist_bridge.py:363`, cần claude CLI thật, có từ phase 9), 2 xfail, 4 skip (3 do container không có node, chạy lại trên host: 166 passed; 1 do thiếu `CHECKLIST_SAMPLE_XLSX`, của phase 1) |
| R-2 | Hồi quy | Tám loại cũ: kho mẫu 64 file + spec worker | không đổi | PASS (65 passed) |
| R-3 | Hồi quy | ruff toàn repo | không thêm lỗi | 11 lỗi, đúng danh sách có sẵn (`run.py:292` + 10 ở `dump_xlsx.py`) |
| S-1 | Acceptance 5/6 | Oracle 20 dòng x 2 trang x 2 viewport = 80 ô (dòng 1-15 giữ nguyên + 16-20 mới) chạy tuần tự trong container `playwright-worker` (Playwright 1.50.1 thật) trên `task-target` thật | không lệch ô nào | PASS 80/80 (`oracle-compare.txt`) |
| S-2 | Thời gian | Lô carousel / network, đo tuần tự | < 65 s | carousel 11.8 s (đúng) / 7.3 s (hỏng); network 3.2-5.5 s; lô lớn nhất 12.1 s |
| S-3 | Acceptance 3/6 | Phân tích Claude bridge trên checklist 22 dòng | chạy được | PASS (22 dòng `manual`, 1 lô, 0 lỗi bridge) |
| S-4 | Acceptance 6 | `PUT /rows` đặt plan oracle dòng 17-20 (`network_state`, không target) | 200 | FAIL (F1): 422 `plan_rejected` `target_missing`; qua được chỉ khi thêm target giả |
| S-5 | Resolve | Resolve trên stack: `resolve.requests` của `network_state`, mô tả carousel | `requests: ["http://task-target:7300/api/checklist/items"]`; `slides=3 active=0` | PASS (thấy ở các lần chạy có kết quả) |
| S-6 | Cổng duyệt | Duyệt khi có dòng chưa resolve | 409 `unresolved_rows` | PASS (`row_nos [22]`); ca `count = 0` đúng nghĩa không dựng được trên stack (F2), phủ bằng unit |
| S-7 | Acceptance 5/6 | Chạy qua `POST /runs` trên stack, đối chiếu ô | khớp oracle | BLOCKED (F2): resolve/run đồng thời trên worker 1 GiB lỗi ngẫu nhiên |
