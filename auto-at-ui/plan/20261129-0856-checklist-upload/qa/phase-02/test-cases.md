# Phase 2 — test cases (QA r1)

Runner: container tạm `docker run --rm` từ `auto-at-ui-playwright-worker:latest` (Playwright 1.50.1), mount `workers/playwright/src` + `packages/contracts/fixtures` read-only. "Dev" = `execute-results.spec.ts` (developer); "QA" = `execute-results.qa.spec.ts` (QA thêm).

| ID | Nhóm | Tiền điều kiện / bước | Mong đợi | Automation | Kết quả |
|---|---|---|---|---|---|
| P2-01 | Happy | Spec 3 test (đạt / sai assertion / timeout) qua `executeRequest` | 3 bản ghi đúng status passed/failed/timedOut, annotation `AUTOAT_ASSERTED` đúng test, status tổng failed, `tests_truncated=false` | Dev `:147` | PASS |
| P2-02 | Happy | Mẫu JSON passed/failed/timedOut/skipped/interrupted/không results | map đúng 6 status, ANSI bị bỏ | Dev `:23` | PASS |
| P2-03 | Happy | Test flaky (fail rồi pass) — mẫu JSON | status passed, flaky true, retries 1, duration cộng | Dev `:41` | PASS |
| P2-04 | Happy | Flaky thật: `describe.configure({retries:2})`, pass ở retry>0 | flaky=true, retries>=1 trong run thật | QA R01 | PASS |
| P2-05 | Biên | Trùng tên: cùng cấp (mẫu) và hai describe khác nhau (thật) | giữ đủ bản ghi, kind artifact không trùng | Dev `:49`, QA R01 | PASS |
| P2-06 | Biên | `test.skip(true)` thật | status `skipped`, run vẫn `passed` | QA R01 | PASS |
| P2-07 | Biên | Annotation có / không description | `description:""` khi thiếu; `[]` khi không có (test timeout trước push) | Dev `:57`, P2-01 | PASS |
| P2-08 | Biên | error_message 499/500/501/5000/rỗng | cắt ở 500, rỗng giữ rỗng | Dev `:68`, QA U01 | PASS |
| P2-09 | Biên | 200 vs 201 test | 200: không cờ; 201: còn 200, `tests_truncated=true`, byPath không có test 201 | Dev `:68`, QA U02 | PASS |
| P2-10 | Biên | Title Việt có dấu / CJK / emoji / toàn ký hiệu / thiếu title; tên attachment `../../x`, rỗng, NUL | kind chỉ `[a-z0-9@-]`, không đường dẫn, không trùng | Dev `:79`, QA U03, U06, R01 | PASS (ghi chú F2: chữ `Đ/đ` bị rơi: `ang-nhap-...`) |
| P2-11 | Biên | Attachment của nhiều lần retry | map đủ cả hai lần, kind đánh số `-2`; status/error lấy lần cuối | QA U04 | PASS |
| P2-12 | Biên | Fail sau retry hết | status failed, flaky=false, error lần cuối | QA U05 | PASS |
| P2-13 | Gắn bằng chứng | Run 3 test thật | mọi `tests[].attachments[].kind` có trong `artifacts[].kind`; có `r1@desktop-screenshot`, `r2@desktop-trace`, `r3@mobile-video`; chỉ 1 `playwright-N` (`.last-run.json`) | Dev `:147` | PASS |
| P2-14 | Bảo mật | Đường dẫn tuyệt đối không lộ trong `tests` | không chứa `/w/test-results`, `/tmp/auto-at-generated` | Dev `:79`, QA R05 | PASS |
| P2-15 | Bảo mật | Attachment `{path}` trỏ file ngoài outputDir (`/etc/hostname`) | không upload nội dung file ngoài; run không hỏng | QA R02 (`test.fail`) | FAIL-ghi-nhận F1 (có sẵn từ trước phase 2): ENOENT, cả run `errored` |
| P2-16 | Biên | Attachment inline (`body`) | không thành artifact, không có trong `tests[].attachments`, run passed | QA R05 | PASS |
| P2-17 | Hồi quy | Spec 1 test kiểu draft ADR-047 | kind artifact = `playwright-output, origin-policy, playwright-2..5, runner-log, artifact-manifest` (baseline trước thay đổi); nội dung `playwright-output` chứa `1 passed`, không có `"suites"`; không `results.json` | Dev `:165` | PASS |
| P2-18 | Đường lỗi | JSON thiếu/hỏng/rác (undefined, null, chuỗi, số, [], {}, `suites` sai kiểu, phần tử null) | `parseJsonReport` trả undefined hoặc `tests:[]`, không ném | Dev `:101` | PASS |
| P2-19 | Đường lỗi | Test treo quá 65 s (SIGKILL, không có results.json) | hành vi xác định: `errored`, `policy_blocked:true`, không khoá `tests`/`tests_truncated`, kết thúc ~65 s (đo 65 063 ms) | QA R03 | PASS |
| P2-20 | Đường lỗi | Source vi phạm policy (import `node:fs`) | trả policy result, không `tests` | QA R04 | PASS |
| P2-21 | Contract | `contract.ts`, `packages/contracts/...` không đổi; fixture execution v1 hợp lệ | `git diff` rỗng; pytest fixtures 6 passed; `contract.spec.ts` xanh | git diff, `test_execution_contract_fixtures.py` | PASS |
| P2-22 | Contract | Source mẫu checklist (viewport, hover, toHaveCSS, route.fulfill/fallback, clock, waitForEvent('page'), attach, annotations.push) qua validator + preflight | được chấp nhận | `contract.spec.ts:115` | PASS |
| P2-23 | Hồi quy | Toàn bộ spec worker (blast radius: server, observability, contract, vision-*) | không spec nào hỏng do phase 2 | full suite | PASS (1 fail do mount read-only, xem report) |
| P2-24 | Stress | — | không cần: chỉ thêm một lần đọc JSON và vòng lặp tối đa 200 test; không đổi trần/lock/query | — | N/A |
