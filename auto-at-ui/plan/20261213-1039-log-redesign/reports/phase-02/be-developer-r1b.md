STATUS: DONE

# Phase 2 (B1) - sửa test theo mặc định bằng chứng mới - be-developer r1b

CONTEXT_CHECK
- conventions: AGENTS.md (đã đọc qua hook); phạm vi chỉ là spec, không có quy ước mới áp dụng
- graphs: playwright-vision-worker (chứa execute.ts và các spec); không đổi file, không đổi import
- blast radius: 0 file non-test bị đụng; 1 file test sửa (`workers/playwright/src/execute-results.spec.ts`)

## Hành vi mới (đọc từ `git diff -- workers/playwright/src/execute.ts`)
- `playwrightEvidenceModes`: thiếu `trace_on_success` / `video_on_success` thì `retain-on-failure` (không còn `on`); `screenshot_on_success` thiếu vẫn `on`.
- Nhánh giữ trace khi pass: `trace_on_success ?? false`. `retainVisualEvidence` (video khi pass): `video_on_success ?? false`.
- Hệ quả: run pass với policy vắng trường chỉ còn ảnh chụp cuối và `.last-run.json` của Playwright; không còn trace, không còn video.

## File sửa
| File | Thay đổi |
|---|---|
| `workers/playwright/src/execute-results.spec.ts:165-188` | Test "a one-test spec keeps the legacy artifact kinds...": danh sách kind kỳ vọng đổi từ `playwright-2..5` thành `playwright-2`, `playwright-3` (screenshot + `.last-run.json`); thêm khẳng định attachment có `screenshot`, không có `trace`, không có `video`. Comment cũ "captured from the unchanged worker" đã được thay bằng ghi chú rằng con số này suy ra từ `execute.ts`, chưa chụp trên run thật. |
| `workers/playwright/src/execute-results.spec.ts:190-203` | Test mới "a one-test spec keeps trace and video when the policy asks for them on success": truyền `trace_on_success: true, video_on_success: true`; kỳ vọng attachment có `trace`, `video`, `screenshot` và 4 file `playwright-N`. |

Các spec khác: đã grep `trace|video|on_success|artifact_policy|webm|.zip|kind` trong `workers/playwright/src/*.spec.ts`.
- `execute-results.qa.spec.ts`: chỉ khẳng định trên `parseJsonReport` (thuần) và kind của attachment; không có khẳng định trace/video khi pass. Không sửa.
- `contract.spec.ts:198-206`: đã kiểm thử `playwrightEvidenceModes` theo hành vi mới. Không sửa.
- `contract.spec.ts:148, 193`, `run-gate.spec.ts`: gọi `executeRequest` nhưng không khẳng định trace/video/kind. Không sửa.
- `observability.spec.ts:92-114`: đã đúng với hành vi mới từ r1. Không sửa.
- `execute-results.spec.ts:149-163` (three-test, policy có `trace_on_failure`/`video_on_failure`): r2 fail giữ trace, r3 timedOut giữ video; khẳng định vẫn đúng. Không sửa.

## Test (output thật)
`npx playwright test src/execute-results.spec.ts --reporter=line` (workers/playwright):
```
Running 10 tests using 1 worker
  1) execute-results.spec.ts:79:1 › names attachment kinds after the test, slugged and numbered when they repeat
     Expected: {"kind": "vi-du-ang-nhap-r7@mobile-screenshot-2", "name": "screenshot"}
     Received: undefined   (execute-results.spec.ts:97)
  1 failed
  3 skipped
  6 passed (5.0s)
```
- Lỗi ở dòng 79 là lỗi sẵn có của mốc, đúng như đã nêu.
- 3 test skip là các test chạy chế độ source cần `/ms-playwright`; không chạy được trên host.
- Hai test sửa ở trên (165, 190) đều skip local, nên **chưa chạy thật**. Khẳng định trong đó suy ra từ `execute.ts`, không từ run thật. Cần chạy trong container ở QA.

`npx tsc --noEmit` (workers/playwright): exit 0, không in gì.

## Việc chưa làm / lưu ý
1. Hai test skip ở trên (dòng 165 và 190) chưa được chạy thật. Khả năng cao nhất cần kiểm: danh sách `playwright-2`, `playwright-3` giả định `.last-run.json` có mặt khi pass; nếu không có thì sẽ chỉ còn `playwright-2`.
2. Không đụng `execute.ts` và các file non-test.
3. Không chạy docker, không commit.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không có

Tiến trình đã mở: không.
