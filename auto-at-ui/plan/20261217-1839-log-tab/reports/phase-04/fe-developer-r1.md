STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md (chỉ là mục lục) + AGENTS.md "Code organization rules" (đọc nguyên văn: thay đổi hành vi kèm test; không có luật UI/dashboard riêng)
- graphs: vision-dashboard (đọc nguyên văn); generation-api.ts còn nằm trong checklist-dashboard (brief)
- blast radius: 16 file phụ thuộc generation-api.ts (brief, depth 2); chỉ thêm export nên không đổi gì ở phía họ. Nền: api-client.ts, generation-types.ts.
CONTEXT_CHECK: ok

## Impact inventory
- Màn hình/route: không (chưa có UI; phase 5).
- Tạo: `apps/dashboard/app/components/log-model.ts`, `log-model.test.ts`.
- Sửa (chỉ thêm, `git diff --stat`: 125 insertions, 0 deletions): `generation-types.ts` (+6: `LogLevel`, `LogLine`, `LogPage`), `generation-api.ts` (+12: import type + `getVisionLog`), `generation-api.test.ts` (+107: 4 test, 3 dòng import).
- Contract BE: `GET /api/v1/vision/explorations/{id}/logs?limit&after&min_level`. Đã đối chiếu từng trường với `vision_logs.py:28-53` (LogLineResponse: id, timestamp, level, service, event, message, fields; LogWindowResponse alias `from`/`to`; SessionLogsResponse: session_id, items, returned, truncated, window, retention_hours, retention_exceeded) và `domain/log_lines.py` (mã: log_store_unavailable, log_store_timeout, log_query_too_heavy, log_store_misconfigured, log_store_unconfigured; `vision_logs.py:62-67` 503/504 body `{"detail": {"code"}}`; `:87` 404 body `{"detail": "Visual exploration not found."}`; 422 do FastAPI, detail là mảng). `min_level` BE chỉ nhận debug|info|warn|error (`:79`), nên `LogLevel` đúng 4 giá trị; `level` của dòng là chuỗi thô (có thể `warning`, `critical` do `levels_at_least`).
- State/design token/responsive/a11y: không áp dụng (không UI).
- Chưa xem bằng browser: không có UI để xem.

## Ladder (đã tìm để tái dùng)
- Lọc log: grep `filterLines|filter.*level` trong apps/dashboard/app: không có. Viết mới; mẫu `vision-progress-timeline-model.ts:54` (`orderedVisionProgress`: Map theo id rồi sort theo thời gian, id) áp dụng lại ý tưởng cho `mergeLines`, không dùng chung vì khác kiểu (`occurred_at`) và cần cắt trần + cờ.
- NFC: `checklist-review-model.ts:327` là hàm cục bộ không export, thuộc miền checklist; không import chéo, dùng `fold` 1 dòng trong log-model.
- Parse thời gian: chỉ có `Date.parse` rải rác (`vision-click-model.ts:46`, `vision-progress-timeline-model.ts:5-6`, `vision-progress-timeline.tsx:17`), không helper xử lý chuỗi không `Z` (Date.parse đọc là giờ local). Viết `parseLogTime`.
- API: `apiRequest` (`api-client.ts:16-30`) và mẫu `getAgentTaskConsistency` (`generation-api.ts:25`) và `getVisualLocators` (`:106`, URLSearchParams); không thêm bộ kiểm kiểu lúc chạy.
- Test fetch: mẫu `generation-api.test.ts` (stub `globalThis.fetch`, `ControlPlaneError`).

## Quyết định (cần phase 5 biết)
1. **Technical details đóng mà tab Log đã chọn = KHÔNG tự làm mới, kể cả lần tải đầu.** `refreshPlan` nhận thêm `detailsOpen` (ngoài `tabVisible` = tab Log đang được chọn); chỉ khi cả `tabVisible && detailsOpen && documentVisible` mới có lịch. Mở lại panel: tải ngay nếu đã quá hạn (0), nếu chưa thì chờ phần còn lại của 15 s; phiên đã xong mà lần tải cuối chưa làm thì làm sau khi mở lại. Lý do: AC 6 ("kể cả đã mở Technical details" vẫn 0 request khi chưa mở tab; panel đóng là người dùng không thấy gì). Test: "Technical details closed while the Log tab stays selected...".
2. Chữ ký `refreshPlan({sessionLive, tabVisible, detailsOpen, documentVisible, finishedAt, lastLoadAt, now}) -> number | null` (ms chờ; 0 = tải ngay; null = không hẹn). `lastLoadAt` là mốc BẮT ĐẦU request gần nhất (thành công hay thất bại, để lỗi thì thử lại sau 15 s), null = chưa tải lần nào. Thiếu `lastLoadAt` thì model không thể trả "không hẹn sau lượt cuối". Chưa tải lần nào: 0 cho mọi trạng thái phiên. Phiên xong: một lần tải tại `finishedAt + 8000`, sau đó null. `finishedAt` NaN/không đọc được, hoặc trước `now` hơn 60 s: null sau lần tải đầu; lệch đồng hồ nhỏ (<=60 s) vẫn hẹn bình thường (không kẹp, để không lặp mãi). `finishedAt` nhận số ms hoặc chuỗi ISO (không `Z` được đọc là UTC). Lưu ý timer: nếu timer nổ sớm vài ms so với `due` thì `lastLoadAt < due` và model hẹn thêm một lượt vài ms; phase 5 nên đặt `lastLoadAt` = `Math.max(now, due)` hoặc kiểm bằng Playwright (AC 6 "đúng 1 request cuối").
3. `emptyReason` nhận `{sessionState, retentionExceeded, loadedAny, retentionHours?, finishedAt?, now?}` -> `{kind, text}`. Ba nghĩa theo plan + nghĩa thứ tư `filtered`: `loadedAny` = đã từng nhận dòng nào (danh sách rỗng là do bộ lọc), vì plan không định nghĩa `loadedAny` nên đây là cách diễn giải của tôi, phase 5 cần xác nhận. Thứ tự: `expired` (`retentionExceeded` thắng cả `loadedAny`) > `filtered` > `arriving` (queued/running, hoặc phiên xong trong <= 10 s; cần `finishedAt` + `now`) > `none_stored`. Số ngày trong chữ lấy từ `retentionHours` (mặc định 720 -> "30 days").
4. `normalizeLevel`: `warning`->`warn`, `critical`->`error` (BE tính critical cùng `error` trong `min_level=error`; để `info` sẽ làm bộ lọc client lệch BE), lạ/không phải chuỗi ->`info`, không phân biệt hoa thường, dùng `Object.hasOwn` (để `constructor`, `__proto__` không lọt).
5. `mergeLines(existing, incoming, max = 5000) -> {lines, trimmed}`: trùng `id` thì bản `incoming` thắng; sắp theo thời gian rồi `id` (so sánh nguyên văn, không locale); dòng có thời gian hỏng xếp đầu; cắt giữ `max` dòng mới nhất, `trimmed` chỉ true khi lần gọi này vừa cắt (caller tự giữ cờ).
6. `logErrorMessage(status, code) -> {message, retry}`: mã đã biết thắng status; 404 đúng chữ plan; 422 "The log request was not valid..." (không retry); mạng hỏng (status undefined/null/0) retry; 503/504 không mã -> như unavailable/timeout; `unconfigured`, `misconfigured`, `log_query_too_heavy` không retry (gợi ý chỉ xem warning/error); 5xx khác retry, 4xx khác không.
7. `getVisionLog(apiUrl, sessionId, {limit?, after?, minLevel?, signal?})`: `limit` chỉ gửi khi đặt (kể cả khi `0`/sai: để BE trả 422), `after` rỗng không gửi, `cache: "no-store"`, GET không CSRF/Idempotency. Ghi chú caller: `after` = timestamp của dòng cuối (BE bao gồm và nhìn lại 5 s).

## Test (output thật)
Baseline trước khi sửa (`npm test`, apps/dashboard): `tests 256 / pass 256 / fail 0 / skipped 0`.
Sau: `npm test` -> `tests 287 / suites 0 / pass 287 / fail 0 / cancelled 0 / skipped 0` (+31: 27 trong log-model.test.ts, 4 trong generation-api.test.ts). exit 0.
`npx tsc --noEmit` -> exit 0, không in gì.
`npx eslint .` -> exit 0, không in gì.
Một lần chạy đầu có 1 test đỏ do tôi gõ sai regex trong test (`/match the current filters/` so với "No log line matches..."); đã sửa test, không đổi code.
Mutation check: chưa làm.

Phủ: level (warning/critical/hoa thường/giá trị độc như `constructor`), service, query (hoa thường, NFC/NFD, ký tự regex là chữ thường, `fields` lồng và vòng tròn, chuỗi 400k ký tự), parseLogTime (Z / không Z / khoảng trắng / offset / rác), mergeLines (khử trùng, thứ tự cùng mili giây ổn định với mọi thứ tự vào, đảo ngược, giờ không Z, id trùng khác nội dung, rỗng, trần N và cờ, mặc định 5000, giờ hỏng), emptyReason (3 nghĩa + filtered, queued, ranh giới 10 s, retention thắng loadedAny), refreshPlan (bảng 2x2x2x2x3 tổ hợp cho cổng hiển thị; chạy/xong; chưa tải; NaN/tương lai/lệch đồng hồ; hết lượt cuối; chuỗi ISO; Technical details đóng), logErrorMessage (404/422/503/504, 5 mã, mã lạ, mạng hỏng, mã thắng status), getVisionLog (URL và mã hoá `:`/`+`/`/`, 5 mã lỗi và 404/422 qua `ControlPlaneError` cộng đối chiếu `logErrorMessage`, lỗi không có JSON body, TypeError mạng, signal đã huỷ).
Mẫu phản hồi 200 trong test được dựng đúng tập khoá mà `tests/test_vision_logs_routes.py:181-190` assert (test route không có literal JSON để chép); giá trị là dữ liệu mẫu, không phải chép nguyên văn.

## Việc ngoài phạm vi / lưu ý
- File mới ghi LF; 3 file sẵn có là CRLF trong working tree (autocrlf=true) và Edit giữ CRLF (kiểm: số dòng CRLF = tổng số dòng). Git sẽ tự chuẩn hoá.
- `hgraph sync` cũng ghi lại docs/graphs/README.md, vision-agent-loop.md, vision-exploration.md (đã bẩn từ trước, tự sinh); không sửa tay.
- Không chạy Playwright, không docker, không đụng backend.

GRAPH_UPDATE
- graph đã cập nhật: vision-dashboard (hgraph add + sync --apply; tổng 45 file)
- file mới đã đưa vào graph: apps/dashboard/app/components/log-model.ts, apps/dashboard/app/components/log-model.test.ts
- hgraph check (không pipe): exit 0; "hgraph check — 11 graph, 764 file source / ✔ Không có vấn đề."
