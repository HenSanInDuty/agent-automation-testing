STATUS: FAIL

QA VERDICT: FAIL

Chi tiết: `../../qa/phase-02/test-report.md` (mục "Vòng 2") và `test-cases.md`.

- F1 gốc đã đóng (C09 xanh; 790/838 chuỗi tấn công bị bỏ). C08 vòng 1 có kỳ vọng ngược, đã đổi thành "Python vẫn từ chối" (PASS).
- F3 (FAIL, C11b/W10): `workers/playwright/src/vision-dom.ts:34-40` — regex `PAGE_TEXT_SENSITIVE` (cờ `iu`) không gập `İ`/`ı` thành `i` như `re.IGNORECASE` của Python. `apİ key`, `cookıe`, `authorızatıon` được worker giữ nhưng `CodexPageTextItem` từ chối, làm mất cả observation. 48/838 lọt.
- Hồi quy: playwright 99 pass, typecheck/ruff sạch, pytest 173 pass + 1 fail (C11b).
- Gợi ý sửa: thay `[İı]` bằng `i` trước khi so regex.
