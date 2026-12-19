---
phase: 4
title: "Model, kiểu dữ liệu, API của dashboard"
status: completed
priority: P2
owner: fe-developer
qa: skip
dependencies: [3]
---

## Mục tiêu

Lớp logic thuần của tab Log, chưa có UI: kiểu dữ liệu, hàm gọi API, và model (lọc, gộp, lý do rỗng, nhịp tự làm mới, thông báo lỗi). Dashboard chỉ chạy `node --test` trên file `.ts`, nên mọi logic nằm ở đây để có test.

## Database Impact

Không đụng.

## File liên quan

Tạo:
- `apps/dashboard/app/components/log-model.ts` + `log-model.test.ts` — logic thuần (không import React). Ladder: chưa có hàm lọc log nào; mẫu: `vision-progress-timeline-model.ts:54`, `vision-provider-model.ts:73`, `vision-operation-model.ts:34`.

Sửa:
- `apps/dashboard/app/generation-types.ts` — thêm `LogLine`, `LogPage` (đúng hợp đồng phase 3: `{session_id, items[{id,timestamp,level,service,event,message,fields}], returned, truncated, window{from,to}, retention_hours, retention_exceeded}`).
- `apps/dashboard/app/generation-api.ts` (cây bẩn: đọc `git diff`; 12 file import nó, chỉ thêm export) — `getVisionLog(apiUrl, sessionId, {limit, after, minLevel, signal})`; theo mẫu `apiRequest` (`api-client.ts:16-27`, đã đọc sẵn `ControlPlaneError.code` từ `detail.code`) và các hàm lân cận trong file; ép kiểu tĩnh như chúng (không thêm bộ kiểm kiểu lúc chạy).
- `apps/dashboard/app/generation-api.test.ts` — test hàm mới (theo mẫu test có sẵn trong file).

Không đụng: component React, `vision-session-detail.tsx` (phase 5), backend.

## Luồng dữ liệu của phase này

Không có luồng chạy: chỉ định nghĩa hàm. Dữ liệu đi `getVisionLog` → `LogPage` → các hàm model (phase 5 gọi).

## Convention áp dụng

- `AGENTS.md` mục "Code organization rules" (thay đổi hành vi kèm test). Dashboard chưa có luật UI riêng (`docs/code-standards.md` chỉ là mục lục).
- Model là file `.ts` thuần để `node --test` với strip-types chạy được; không import `.tsx`.
- Chuỗi giao diện tiếng Anh inline như toàn màn Vision.

## Graph liên quan

- Đọc trước: `docs/graphs/vision-dashboard.md`; `hgraph brief apps/dashboard/app/generation-api.ts`.
- Sau: `hgraph add vision-dashboard apps/dashboard/app/components/log-model.ts` (cùng test), `hgraph sync vision-dashboard --apply`, `hgraph check` và đọc exit code trực tiếp (không `--changed`).

## Các bước thực hiện

1. Đọc `generation-api.ts` (mẫu gọi API, xử lý lỗi, `signal`) và `generation-api.test.ts`; đọc kiểu response thật trong `apps/control-plane/api/v1/routes/vision_logs.py` (phase 3 đã xong).
2. Thêm kiểu vào `generation-types.ts`; thêm `getVisionLog`.
3. Viết `log-model.ts`:
   - `normalizeLevel(raw)` (`warning` → `warn`; lạ → `info`), `levelRank`, `filterLines(lines, {minLevel, service, query})` (query so khớp không phân biệt hoa thường trên `event`, `message`, giá trị `fields`).
   - `mergeLines(existing, incoming)` — khử trùng theo `id` (backend gửi lại cửa sổ nhìn lại 5 giây nên dòng trùng là bình thường), sắp tăng theo `timestamp` rồi `id`, giữ tối đa N dòng (cắt đầu cũ nhất, ghi cờ cắt).
   - `emptyReason({sessionState, retentionExceeded, loadedAny})` → ba nghĩa: đang chạy hoặc vừa xong ("logs arrive a few seconds after events"), phiên cũ trong hạn ("no log lines were stored for this session"), quá hạn ("logs are kept for 30 days").
   - `refreshPlan({sessionLive, tabVisible, documentVisible, finishedAt, now})` → khoảng chờ kế tiếp (15 giây khi phiên đang chạy, tab đang hiện và trang visible; một lần tải cuối khoảng 8 giây sau khi phiên kết thúc; ngoài ra không tự làm mới). Không đặt timer trong model: chỉ tính.
   - `logErrorMessage(status, code)` → câu chữ và có cho Retry hay không (404 "You do not have access to this session's log" — route không bao giờ trả 403; 503 `log_store_unavailable` "The log store is unavailable. The session itself is not affected."; `log_store_unconfigured`; `log_store_misconfigured`; `log_query_too_heavy`; 504 `log_store_timeout`; mã lạ; mạng hỏng).
   - Nút Copy ở phase 5 tự gọi `lines.map((l) => JSON.stringify(l)).join("\n")` (không cần hàm model riêng).
4. Test; tsc; eslint; graph.

## Unit test phải viết

- `log-model.test.ts`: lọc theo level (kể cả `warning`), service, query (không phân biệt hoa thường; tiếng Việt có dấu NFC/NFD — dự án từng có sự cố NFC; ký tự regex; `fields` lồng; chuỗi dài); `mergeLines`: khử trùng, thứ tự ổn định, trần N và cờ cắt, `id` trùng nhưng nội dung khác, đầu vào đảo thứ tự, mảng rỗng; ba nghĩa của "rỗng" (+ phiên vừa xong ≤ 10 giây mà trống; `retentionExceeded` thắng `loadedAny`; phiên `queued`); `refreshPlan` cho bảng đủ tổ hợp (chạy/không × tab hiện/ẩn × document hiện/ẩn × mới xong/xong lâu × chưa tải lần nào; `finishedAt` NaN hoặc trong tương lai; `now < finishedAt`; sau lượt cuối trả "không hẹn"; Technical details đóng mà tab Log đã chọn: chốt hành vi và test); `logErrorMessage` cho 404/422/503/504, từng `code` đã liệt kê và `code` lạ.
- `generation-api.test.ts`: URL và tham số đúng (`after`, `min_level` được mã hoá URL; `limit` không gửi khi không đặt); lỗi 503/504 mang `detail.code` và lỗi không có JSON body; `signal` đã huỷ trước khi gọi; mẫu phản hồi 200 chép từ test route của phase 3 (không tự viết).
- Lệnh trong `apps/dashboard`: `npm test`, `npx tsc --noEmit`, `npx eslint .` (baseline trước plan: 249 pass, 0 lỗi; số test phase 1 cộng thêm).

## Tiêu chí xong (checklist)

- [ ] Kiểu `LogLine`, `LogPage` khớp hợp đồng của route thật (đối chiếu từng trường).
- [ ] `log-model.ts` không import React hay `.tsx`.
- [ ] Test mới xanh; `npm test`, `tsc`, `eslint` sạch.
- [ ] `hgraph check` exit 0; file mới đã vào graph `vision-dashboard`.

QA: bỏ (chưa có UI, test thuần của developer và leader là đủ).

## Rủi ro & tín hiệu nhận biết hỏng

- Hợp đồng lệch backend (tên trường, `detail.code`): đọc route thật chứ không dựa vào ghi chú; test dùng mẫu phản hồi chép từ test route của phase 3.
- `generation-api.ts` có 12 file import: đổi chữ ký hàm có sẵn sẽ vỡ nhiều chỗ; chỉ thêm export.
- Mốc thời gian: dùng `Date.parse` và chịu được chuỗi ISO có `Z` và không có `Z`.
