STATUS: DONE

# Khảo sát dashboard — checklist scan-first (CHỈ ĐỌC)

CONTEXT_CHECK
- conventions: `docs/code-standards.md` (chỉ mục) + `AGENTS.md` (nguồn thật; đọc nguyên văn). Không có luật riêng cho FE; dashboard bám pattern file cùng loại. Quy ước nội bộ graph: mọi chữ người dùng thấy nằm trong `checklist-words.ts`, spec UI so khớp từng chuỗi.
- graphs: `checklist-dashboard` (61 file; related `checklist-upload`, `vision-dashboard`)
- blast radius: `hgraph brief` cho `checklists/` + `checklist-words.ts`: 26 file bị phụ thuộc (depth 2), 2 file nền (`checklist-model.ts`, `checklist-types.ts`). `apps/dashboard/app/checklists` chưa thuộc graph nào theo brief (thư mục, không phải file; các file con đã có trong graph). Ngoài graph: 53 file gọi vào (chủ yếu `components/vision-*`), không liên quan checklist trực tiếp.

Ghi chú phương pháp: không chạy trình duyệt/next dev/Playwright/test. Số từ lấy bằng cách chạy `guideFor`/words thật qua node (script trong scratchpad, không sửa repo). Đã xem 2 ảnh (`pg-box-desktop.png`, `mt-sheet-desktop.png`). Chưa xác minh bằng mắt trạng thái nào khác.

---

## 1. Luồng hiện tại, đếm thật

Hai lối vào, cùng một đích. Số liệu cho checklist 154 dòng, 103 check (cỡ 437f7a10), second person bật.

### Lối A: tạo xong rồi lập kế hoạch ở trang checklist (mặc định)
| # | Việc | Bấm/nhập | Chờ | Chữ phải đọc |
|---|---|---|---|---|
| 1 | `/checklists` mở hộp tải lên | 1 | | `listWords.description` (~35 từ) |
| 2 | chọn file, (chọn sheet), kiểm map cột, nhập URL/bấm chip site, "Create checklist" | 3-5 | đọc file | `uploadWords.fileHint` 45 từ, `rowRule` 55 từ (`checklist-model.ts:234-277`) |
| 3 | thẻ bước 2 "Let Claude plan..." | 1 (`Plan the checks with Claude`) | | thẻ 86 từ (đo bằng `guideFor`) |
| 4 | hộp xác nhận | 0-1 tick "find" + 1 "Send and plan" | | hộp: 78 từ mô tả + 9+33 (ô đọc trang) + 20+59 (ô tìm phần tử) = ~199 từ (`plan-dialog.tsx:49,56-57`; `checklist-words.ts:224-225,613,858-859`) |
| 5 | Claude lập kế hoạch | | ~2 phút (`minutesForPlanning(154)`="about 2 minutes", `review-model.ts:114`) | thẻ "analyzing" 65 từ |
| 6 | (nếu đã tick ô find và trang còn mở) tự tìm phần tử, nếu không thì bấm `Find the elements on the page` | 0-1 | `minutesForGroups` (`review-model.ts:116`: g*10/2/60 .. g*45/2/60 phút; ví dụ 25 nhóm = 3 đến 10 phút) | thẻ bước 3: **141 từ** ("Review the plan, then find the elements") |
| 7 | duyệt: lọc "Needs a look", mở từng dòng | 1 + 1/dòng | | bảng 7 ô lọc (`review-table.tsx:23-71`) |
| 8 | sửa dòng: 4-6 điều khiển cho mỗi phần tử (`row-sheet.tsx:112-158`), gõ đúng chữ có dấu | ~5/dòng | | |
| 9 | "Save all" (+ hộp cảnh báo nếu tước quyền duyệt / approved) | 1-2 | | |
| 10 | sau lưu: state quay về analyzed, `setResolve(null)` (`page.tsx:409`), phải bấm Find lại | 1 | lại chờ như bước 6 | `saveConsequence` (`review-model.ts:818`) |
| 11 | duyệt | 1 thẻ + 1-2 hộp (tick "run anyway" nếu có dòng không tìm thấy) | | thẻ 92 từ |
| 12 | chạy | 0-1 ("Approve and run" gộp) | chờ run | thẻ 82 từ |

Tối thiểu không sửa dòng nào: ~10-12 lần bấm/nhập, 3 lần chờ (plan, find, run). Mỗi vòng sửa-lưu thêm: ~5/dòng + 1 lưu + 1 find lại + 1 lần chờ find.
Lối B (một hộp): tick "plan now" + (đọc trang mặc định đã tick) + tick "find after" trong hộp tải lên (`upload-dialog.tsx:288-291`) gom bước 3-4 vào hộp tải lên, nhưng thêm 3 ô tick vào một hộp đã dài.

### 3-5 điểm nhiều khả năng làm "khó xài" nhất (có bằng chứng)
1. **Hai (ba) ô tick với chữ dài, người dùng không đủ thông tin để chọn.** Hộp plan 199 từ, hai ô; ô "find" mặc định tắt (`plan-dialog.tsx:44`) nên đường mặc định buộc một bước tìm riêng; hộp tải lên lặp lại cả ba (`upload-dialog.tsx:288-291`). Ảnh `pg-box-desktop.png` xác nhận: hộp chiếm gần cả màn hình trước khi chạm gì.
2. **Vòng lặp duyệt, tìm, sửa, lưu, tìm lại.** Thẻ bước 3 vừa bảo duyệt vừa bảo tìm (141 từ) trong khi duyệt chưa biết trang có gì; mọi sửa/lưu làm mất kết quả tìm (`page.tsx:405-412`, `saveConsequence`, `foundStale` `checklist-words.ts:532`). Mỗi vòng chờ lại phút.
3. **Sửa một dòng = mô tả phần tử bằng chữ, mù.** `Editor` + `ElementFields` (`row-sheet.tsx:96-222`): chọn "Find it by", loại phần tử, chữ trên nó, "Part of the page", gợi ý `Use "..."`; phải khớp chính xác chữ, dấu, hoa thường (`sheetWords.findHelp`, `checklist-words.ts:538`). Không có ảnh phần tử ở bất kỳ chỗ nào trước khi chạy (ảnh chỉ có ở Results: `screenshot-dialog.tsx:21-23`). Ảnh `mt-sheet-desktop.png`: một dòng 3 phần tử đã dài hơn một màn hình.
4. **Giải thích bằng chữ thay cho bằng chứng.** `foundSentence` ca "không đọc được trang" dài ~60 từ để nói "bạn không cần đổi gì" (`review-model.ts:577`); `approveWords.notFound*` + ô "run anyway" (`checklist-words.ts:653-666`) đẩy quyết định kỹ thuật cho người duyệt.
5. **Quá nhiều khái niệm cùng lúc:** 7 state (`stateWords`, `checklist-words.ts:334`), hành trình 6 bước + thẻ + tab Plan/Results, 4 thẻ số (`plan-overview.tsx:26-38`), 8 điều khiển lọc, 8 loại "attention" (`review-model.ts:582`), tách "fix" và "look", khoá/mở khoá sửa, "Plan again", người thứ hai. Không có lỗi riêng lẻ, nhưng tổng độ nặng là cái user cảm thấy.

---

## 2. Luồng mới, màn hình/component đổi

Nguyên tắc ladder: ưu tiên **giữ `ResolveEntry`** làm hợp đồng hiển thị. Nếu backend điền `row.resolve` cho dòng đã gắn (count 1, tag, name, thêm `element_id`, `crop`) thì `resolveTag`, `rowResolveTag`, `attentionItems`, `approvalSummary`, `cardFoundCounts`, `partViews`, thẻ Approve, ma trận kết quả chạy tiếp không sửa. Phần lớn công việc FE là THÊM (ảnh cắt, bộ chọn, trạng thái quét) và BỚT (hai ô tick, bước tìm).

| Khu vực | Hiện tại | Mới | Dẫn chứng |
|---|---|---|---|
| Nút lập kế hoạch + hộp | `PlanDialog` 2 ô (`readPage` mặc định bật, `find` mặc định tắt) | 1 ô duy nhất "Scan the page first" (mặc định bật; contract yêu cầu tắt được theo từng request), bỏ ô find. Mô tả rút còn 1 hint | `plan-dialog.tsx:44-45,56-57`; `upload-dialog.tsx:55-57,196-197,288-291` |
| Gửi `read_page` | `requestAnalysis(..., readPage)` | cùng cờ; ngữ nghĩa đổi thành "quét + đọc" (không cần field mới nếu BE tái dùng `read_page`; xem ASK_PM 4) | `checklist-api.ts:15` |
| Thanh 6 bước | `journeySteps` | giữ 6 bước ở P2; đề xuất gộp Review+Approve thành 5 bước (ASK_PM 1). Với checklist toàn dòng đã gắn, state nhảy `analyzing` đến `resolved` nên bước 3 "Review" không còn là bước riêng | `checklist-words.ts:345-352`; `review-model.ts:51` |
| Khối "Review the plan, then find the elements" | thẻ `analyzed`, 141 từ, nút `find` | còn dùng cho dòng chưa gắn: "Find the other N elements" (nút `find` giữ cho dòng tả tay/checklist cũ). Dòng đã gắn: thẻ `resolved` mới "Check the N uncertain rows, then approve" | `review-model.ts:1013-1021` |
| Auto-find D3 (tick + sessionStorage) | `findAfterPlan`, `checklist-storage.ts` | đề xuất xoá (ASK_PM 2); `findElements` và polling resolve giữ cho legacy | `page.tsx:67,103-108,192-194,216-229,246-251,384-390`; `checklist-storage.ts` (76 dòng) |
| Bảng duyệt | cột How / On the page; badge tag + attention | thêm ảnh cắt trong cột "On the page" (2 ảnh nhỏ desktop/mobile, `h-16` như `screenshot-dialog.tsx:23`), badge "unsure/unbound/one screen only" | `review-table.tsx:127-135` |
| Bộ lọc "cần xem" | đã có: checkbox `attention` + thẻ số "Needs a look" (fix/look) + sắp xếp "Needs a look first" | **tái dùng nguyên**; chỉ thêm loại attention (`unbound`, `unsure_bind`, `one_screen`, `hidden_on_mobile`). Dòng đã gắn chắc chắn không rơi vào "fix" nên số trên thẻ giảm | `review-model.ts:582-635`, `plan-overview.tsx:33-38`, `review-table.tsx:58-61` |
| Bảng sửa một dòng | `ElementFields` (gõ tay) | thêm khối "Element on the page": nhóm radio ứng viên (top-3 của Claude + ô tìm) kèm ảnh cắt; phần tả tay thành `Disclosure` "Describe it yourself" (vẫn giữ lối thoát). Sửa chữ/role/name của target đã gắn xoá `element_id` (bỏ gắn) | `row-sheet.tsx:96-165,194-202` |
| Hiển thị "found" | `foundSentence`, `partViews`, `resolveTag` | **vẫn dùng** khi dòng gắn sẵn: `Found` block (`row-sheet.tsx:31-57`) đổi nội dung: ảnh cắt thay đoạn chữ, "Technical details" giữ. `foundSentence` nhánh `count===1` (`:564-569`) giữ; nhánh 0/nhiều/`resolve_missing` chỉ còn cho dòng chưa gắn/legacy. `partViews` (nhiều target) giữ: mỗi `ResolvePart` thêm `element_id`/`crop` | `review-model.ts:498-578` |
| Phần API (network_state) | `url_pattern` chọn từ `row.resolve.desktop.requests` sau khi find | chọn từ bản đồ request ngay sau khi lập kế hoạch | `row-sheet.tsx:68-79`; `checklist-words.ts:75`; `review-model.ts:572` |
| Thẻ Approve / hộp duyệt | liệt kê dòng chưa khớp + ô "run anyway" | giữ; với dòng gắn sẵn danh sách này gần như rỗng. Thêm một dòng "N rows were checked against a scan of the page on <ngày>" (độ tươi) | `approve-dialog.tsx`, `approvalSummary` `review-model.ts:725-741` |
| Results | ảnh cắt của lần chạy | không đổi; có thể thêm nút "So sánh với ảnh cắt lúc quét" (không làm ở P1) | `result-matrix.tsx:27-28` |

### Component: tạo / sửa / xoá
- **Tạo** (ladder ở mục 8): `checklists/_components/element-crop.tsx`, `checklists/_components/element-picker.tsx`, `checklist-scan-model.ts` (+ `checklist-scan.test.ts`). Dòng trạng thái quét dùng `<p data-testid="page-read-line">` có sẵn, không tạo component mới.
- **Sửa nặng:** `checklist-review-model.ts` (1254 dòng; guideFor, attentionItems, planGap/targetWay, approvalSummary), `checklist-words.ts` (868), `row-sheet.tsx`, `plan-dialog.tsx`, `upload-dialog.tsx`, `[id]/page.tsx`, `checklist-types.ts`, `checklist-api.ts`, `review-table.tsx`.
- **Sửa nhẹ:** `plan-tab.tsx`, `plan-overview.tsx` (caption), `results-tab.tsx` (không bắt buộc), `approve-dialog.tsx`, `journey.tsx` (nếu gộp bước).
- **Xoá/thu nhỏ:** phần find-after-plan của `checklist-storage.ts` (+ `.test.ts`), `findWords.box/boxHint` (`checklist-model.ts:222-226`), `rememberFindAfterPlan` trong upload-dialog, một phần `page.tsx` (~17 dòng tham chiếu tick).

---

## 3. Trạng thái phải vẽ

Mẫu tái dùng: `Notice tone` (`components/agent-ui.tsx:51`), `StatusBadge` + `ResolveTag`, dòng `page-read-line` (`page.tsx:523`, text từ `pageReadLine` `review-model.ts:871-889`), `Alert` (`page.tsx:505`), `Disclosure`, `LoadingState/EmptyState/ErrorState` (`components/states`).

| Trạng thái | Hiện ở đâu | Mẫu tái dùng | Ghi chú |
|---|---|---|---|
| Đang quét | dòng `page-read-line` + progress trong thẻ `analyzing` | `pageReadWords.reading` ("Reading the page…") đã có; `progressOf` thẻ | cần `scan.state="running"` hoặc dùng `AnalysisStatus.page="pending"` đã có (`checklist-types.ts:36`) |
| Quét xong | dòng `page-read-line`: "Scanned N elements on desktop and mobile" | `pageReadWords.read` | thêm số phần tử + thời điểm |
| Quét hỏng/quá giờ (vẫn lập kế hoạch) | dòng + `Notice warning` trên bảng | `pageReadWords.missing` đã gần đủ ("The page could not be read...") | thêm nhánh lý do `timeout` / `load_failed` / `too_large`; dòng tả tay ở lại mọi nơi như hiện nay |
| Trang không được phép quét | dòng `page-read-line` | `pageReadWords.originNotAllowed`/`disabled`/`notAsked` đã có (`checklist-words.ts:864-866`) | không cần làm mới; chỉ đổi ngữ ("scanned" vs "read") |
| Bản đồ rỗng (quét ok, 0 phần tử) | `Notice warning` + mọi dòng check thành "unbound" | `EmptyState` nhỏ trong picker | khác với "quét hỏng": trang có thể là SPA chưa render |
| Dòng đã gắn / chưa gắn / Claude không chắc | badge cột "On the page" + attention | `resolveTag` (found) + attention `unsure` (`confidence < 0.6`, `lowConfidence` `review-model.ts:26`) | thêm 2 `AttentionKind`: `unbound` (level fix), `unsure_bind` (level look) |
| Ảnh cắt không tải | thay bằng chữ tên phần tử (+ link "Open image") | đúng mẫu `ScreenshotButton`: `onError → <a>` (`screenshot-dialog.tsx:19,22`) | giữ hành vi |
| Phần tử chỉ có ở một khung | badge "Only on desktop/mobile" cạnh ảnh; ảnh khung kia thay bằng ô trống có chữ | `partsWords.problemMark` kiểu `data-problem` (`row-sheet.tsx:42`) | quyết định mức: look hay fix (ASK_PM 5). Kind `desktopOnly` đã miễn mobile (`not_applicable`) |
| Checklist cũ không có bản đồ | không dòng quét; giữ thẻ bước 3 và nút Find như cũ; không hiện ô ảnh | toàn bộ nhánh `resolve` hiện tại | điều kiện: `scan?.state` vắng hoặc `none`. Phải được test hồi quy (AC 8) |
| Dòng gắn nhưng trang đổi lúc chạy | Results: "not found" | `codeWords` (`checklist-words.ts:749`) có `target_unresolved` | cần 1 câu riêng "The element on the page changed since the scan" (AC 10) |

---

## 4. Dữ liệu dashboard cần từ API (đề xuất tối thiểu cho BE)

Tái dùng hết sức có thể; chỉ cái cần thật mới là route mới.

1. **Trạng thái quét** — mở rộng `AnalysisStatus` (`checklist-types.ts:37`, đã có `page`, `page_reason`). Ưu tiên không route mới:
   - `page` thêm giá trị `"scanning"`? Dễ hơn: giữ `pending|read|partial|missing|off` và thêm `scan?: { state: "none"|"running"|"done"|"partial"|"failed"; scanned_at: string|null; elements: number; requests: number; viewports: { desktop: "ok"|"failed"; mobile: "ok"|"failed" }; truncated: boolean; reason?: "timeout"|"load_failed"|"too_large"|... }`.
2. **Bản đồ phần tử** — route mới `GET /api/v1/checklists/{id}/scan` (hoặc `/scan/elements`), phân trang nếu > 500:
   ```
   ScanElement = { id: string;                    // mã ổn định trong một lần quét ("e12")
                   role: string; tag?: string; name: string|null;   // chữ trang, đã cắt 80
                   within: "banner"|"navigation"|"main"|"complementary"|"contentinfo"|"outside"|null;  // trùng `Within` D21
                   screens: { desktop: Presence; mobile: Presence };  // "visible"|"hidden"|"absent", kèm unique:boolean
                   crop: { desktop: boolean; mobile: boolean };
                   preview?: { cursor?: string|null; opens_new_tab?: boolean; href_path?: string|null; hover_changes?: boolean } }  // chỉ xem trước, không bao giờ là verdict
   ```
   Không gửi locator cho FE (không cần; giảm bề mặt).
3. **Ảnh cắt** — route mới đọc inline, kiểu `runs.py:534-563` (`Response(content, media_type=…)`, quyền `READ`, 404 cho cả "không phải của bạn"): `GET /api/v1/checklists/{id}/scan/elements/{element_id}/crop?viewport=desktop|mobile`. URL dựng bằng hàm giống `artifactDownloadUrl` (`api-client.ts:32`). Cần kích thước nhỏ (đề xuất ≤ 320x160, webp/png) và `Cache-Control` ổn định theo scan; FE dùng `<img loading="lazy">` đã là pattern.
4. **Liên kết dòng ↔ phần tử** — mở rộng kiểu có sẵn: `TargetRef.element_id?: string|null` (`checklist-types.ts:24`) giữ nguyên `role/name/...` làm bản mô tả (snapshot). Lợi: `targetPhrase`, `planSentence`, `targetWay` (role_name) chạy y nguyên cho dòng gắn; hash kế hoạch dòng cũ không đổi (không có field). Thêm tuỳ chọn `RowPlan.bind?: { source: "scan"|"hand"; sure: boolean }` hoặc dùng `confidence` sẵn có. Với `targets[]` mỗi phần tử có `element_id` riêng.
5. **`row.resolve` cho dòng gắn** — BE điền `ResolveEntry` từ bản đồ (count 1/0 theo khung, `tag`, `name`, `html_excerpt` rỗng) + hai field tuỳ chọn `element_id`, `crop?: boolean`. Đây là đòn bẩy lớn nhất giữ nguyên code FE hiện có (mục 2).
6. **Bản đồ request** — `GET /api/v1/checklists/{id}/scan/requests`:
   ```
   ScanRequest = { id: string; method: string; path: string;      // không query có giá trị; query_keys: string[]
                   status: number; content_type: string|null; kind: "xhr"|"fetch"|"document"|"image"|"script"|…;
                   screens: Viewport[]; json_keys?: string[] }       // đường dẫn trường ("items[].title"), KHÔNG giá trị
   ```
   Dashboard dùng làm: (a) picker cho `network_state.url_pattern` (thay `resolve.requests`), (b) các kiểm tra mới.
7. **Kiểu check mới** — `checkKindSpec` (`checklist-words.ts:42-83`) phải mirror server; cần BE cố định `PARAM_RULES` mới: `request_ok` (không có request lỗi), `link_ok` (link hỏng), `image_loaded`, `text_matches_api` (field: `request_id`, `json_path`, kèm `element_id`). `KindField.type` thêm `"request"` và `"request_field"` (choice động từ bản đồ).
8. **Danh sách checklist** — không cần gì mới; `ChecklistSummary` giữ.
9. Quyền: crop và bản đồ cần cùng quyền READ như checklist; phiên bản `ChecklistViewer` giữ.

---

## 5. Phần API trên màn hình

- **Hiện nay:** dòng `network_state` chọn request ở bảng sửa: `Setting` khi `field.key==="url_pattern" && check_kind==="network_state"` lấy `row.resolve?.desktop?.requests ?? []` rồi dựng `<select>` (`row-sheet.tsx:68-79`), hint "The list appears after the elements were looked for" (`checklist-words.ts:75`). Nếu rỗng thì quay về ô text. `foundSentence` ca `tag==="network"`, count 0: "choose which data request to delay or block, under Settings" (`review-model.ts:572`). Chỉ khung desktop; chỉ sau khi Find.
- **Mới:** request từ `scan/requests`; label mỗi option = `GET /api/items · 200 · json` (không có giá trị); lọc theo kind `xhr/fetch`; Claude có thể điền sẵn `url_pattern` nên dòng thành "đã gắn" mà người duyệt không phải chọn. Hiển thị "N data requests were seen when the page loaded" trong dòng quét.
- **`checkKindSpec`:** thêm 4 kind (mục 4.7). `needsElement`: `request_ok`=false, `link_ok`=true (hoặc cả trang nếu không element?, hỏi PM), `image_loaded`=true, `text_matches_api`=true. `desktopOnly` cho từng cái. `multiTargetKinds` (`checklist-words.ts:100`) có thể thêm `link_ok`, `image_loaded`.
- **Bảng sửa dòng:** `Setting` thêm hai nhánh render: picker request và picker trường JSON (phụ thuộc request đã chọn). Không mở rộng `NativeSelect` mới; dùng `NativeSelect` với `optgroup` (đã có thành phần, đủ cho vài chục request).
- Privacy: hiển thị `path` và tên trường; cấm hiển thị giá trị (và FE không có giá trị để hiển thị vì BE không trả).

---

## 6. Responsive và a11y

- **Bảng duyệt 390px:** `DataTable stacked` (`data-table.tsx:22,29`) đã biến mỗi hàng thành khối có nhãn dưới `sm` (640). Ảnh cắt đặt trong ô "On the page": 2 ảnh `h-16`, `object-cover object-top`, `max-w-full`; mỗi hàng thêm ~70 px chiều cao ở stacked. Giới hạn số ảnh: lazy load; chỉ ảnh khung đang hiển thị khi dòng chỉ có một khung. Tiêu chí hiện có `scrollWidth <= viewport` (graph "Chạm vào đây"; spec `1155`, `1528`) phải thêm ảnh vào kiểm.
- **Tên cho ảnh:** `alt` = `Crop of the ${roleWord} "${name}" on ${desktop|mobile}, row N`; theo mẫu `resultWords.screenshotAlt` (`checklist-words.ts:718`). Ảnh bấm được: `<button aria-label="Enlarge crop ...">` như `screenshot-dialog.tsx:21`. Phần tử không tên: alt "unnamed {tag}". Khi ảnh lỗi thì chữ thay ảnh (đã là pattern).
- **Bộ chọn phần tử bàn phím:** dùng nhóm radio native (`<fieldset><legend>` + `<input type="radio">` mỗi ứng viên) + ô tìm `Input type="search"` đứng trước. Mũi tên chuyển, Enter/Space chọn, không bẫy focus, không cần thư viện. Không dùng combobox tự dựng (không có `Command`/`cmdk` trong `components/ui`; có `popover.tsx` và `select.tsx` nhưng Radix Select không hợp với tuỳ chọn có ảnh).
- Contrast/tone: dùng `StatusBadge` tones có sẵn; không dùng màu làm tín hiệu duy nhất (đã là quy ước: "each is a word and a number").
- Sheet mobile: `SheetContent w-full` (`row-sheet.tsx:251`) đã full-width; picker cần cuộn trong vùng `overflow-y-auto` có sẵn (`:256`).

---

## 7. Blast radius

Đếm bằng grep/`wc`, không chạy test.

| Nhóm | Sửa | Tạo | Xoá/thu | Ghi chú |
|---|---|---|---|---|
| Dashboard source (`apps/dashboard/app`) | ~14 | 3-4 | 1 phần (`checklist-storage.ts`) | model 1254 dòng, words 868 dòng là hai điểm nóng |
| Unit test (`*.test.ts`) | 5 (pageread 16 tham chiếu, review-rules 91, second-person 21, review-model 15, multitarget 11) | 2-3 | `checklist-storage.test.ts` thu nhỏ | 161 tham chiếu tới hàm sẽ chạm: `guideFor, foundSentence, resolveTag, rowResolveTag, partViews, cardFoundCounts, approvalSummary, pageReadLine, findWords, attentionItems` |
| Playwright spec | `checklist-dashboard.spec.ts` (1739 dòng, ~100 test), `checklist-upload.spec.ts` (1 chỗ `:329` kỳ vọng "Looking on the page") | 1 spec mới cho scan | | |
| Mock | `fixtures/checklist-api-mock.ts` (492 dòng): thêm state/route scan, crops (PNG nhỏ), requests, `resolveOf` cho dòng gắn | | | mọi spec UI đi qua đây |
| Graph | `checklist-dashboard` thêm 3-4 file mới | | | |

**Phần `checklist-dashboard.spec.ts` sẽ vỡ khi bỏ bước tìm phần tử** (đếm sơ bộ theo tên test, cần xác nhận khi cook):
- `:81` "every state shows its own next step" (map `analyzed: "Find the elements on the page"` ở `:82`).
- `:104-190` nhóm "plan / page reading": hộp có hai ô, câu "sends true/false", dòng kết quả đọc trang (đổi theo ngữ mới).
- `:249-336` "matched elements are read, polled until done and labelled per row" và các test nhãn/sheet dựa `resolve` + `matched-*` (3 `matched-` testid).
- `:424-440`, `:1166-1190` các test "rows not found / page not read" (nhánh legacy còn, nhưng nguồn dữ liệu mock đổi).
- **Cả nhóm D3** `:574-660` (7 định nghĩa, 2 cái chạy vòng): "planning ends with the search box unticked", "with the box ticked, one search starts by itself", "cold load drops the tick", "fresh tick of the right requester" — vỡ hoàn toàn nếu bỏ tick; bị xoá hoặc viết lại.
- `:651` "coming back: a search that finished while away".
- `:674-706` author/approver card (nội dung thẻ `analyzed`/`resolved`).
- `:748-784` fallback 409/422 (danh sách dòng không khớp, vẫn là legacy).
- `:845-950` bộ replan: `928` ("with the box ticked ... exactly one search starts") và `939` ("unticked ... no search").
- `:1087`, `:1109` (network check chọn request từ danh sách).
- `:1570-1700` nhóm "several elements" và "no question" (nguồn `resolve` mock).
- Ước tính: **~25-30 test cần sửa, ~9-10 test xoá hoặc viết lại hẳn**, ~60 test không chạm (class/bulk/D16/D17/results).
- `checklist-upload-qa.spec.ts` (0 tham chiếu find): an toàn. `checklist-phase10-qa`/`spec-corpus` không dựng UI: không chạm.

---

## 8. Ladder cho cái định tạo mới

| Mới | Đã tìm | Vì sao không đủ |
|---|---|---|
| `element-crop.tsx` (thumb + phóng to) | `ScreenshotButton` (`screenshot-dialog.tsx:15-36`): button + `<img onError→link>` + `Dialog` phóng to + `useFocusReturn` | Gắn cứng với `ResultCell` + `artifactDownloadUrl(run_id, artifact_id)` và `resultWords`. Cách làm: tách phần chung thành prop `url`/`alt`/`title` (sửa nhỏ file này) rồi bọc lại; **chỉ tạo file mới nếu tách không gọn**. Ưu tiên: sửa `ScreenshotButton` nhận `src` thay vì `cell` (đổi call-site duy nhất `result-matrix.tsx:27`). |
| `element-picker.tsx` | `ElementFields` (`row-sheet.tsx:96`), `NativeSelect`, `Input type=search`, `Disclosure`; `RowFilters` search (`review-table.tsx:25-28`) | Không có control nào hiển thị ảnh trong lựa chọn; `NativeSelect` không có ảnh. Radio group native + `ElementCrop` là cách rẻ nhất. Không dependency mới. |
| `checklist-scan-model.ts` | `checklist-review-model.ts` đã 1254 dòng; `checklist-model.ts` 295 dòng | Đã vượt cỡ hợp lý; code pure mới (badge, `AttentionKind` mới, merge candidate, label request) nên ở file riêng có test riêng. `checklist-review-model.ts` chỉ import. |
| Dòng trạng thái quét | `pageReadLine` + `<p data-testid="page-read-line">` (`page.tsx:523`), `pageReadWords` | Đủ, chỉ thêm chuỗi. Không tạo component. |
| Hộp xác nhận 1 ô | `PlanDialog` + `HintedCheckbox` | Đủ; bớt một ô. |
| Danh sách request | `Setting` + `NativeSelect` (`row-sheet.tsx:63-90`) | Đủ. |
| Thẻ "check uncertain rows" | `guideFor` nhánh `resolved` (`review-model.ts:1022-1026`) | Đủ, thêm biến thể. |
| Bộ lọc "cần xem" | `RowFilters.attention`, `needsLook`, `attentionLevel`, `PlanOverview` card | **Đã có**, chỉ thêm loại. Không tạo mới. |
| Trạng thái quét hỏng | `Notice` (`agent-ui.tsx:51`), `replanWords.failedTitle` kiểu | Đủ. |

Không thêm dependency.

---

## 9. Đề xuất chia phase phía dashboard

**Có nên làm mockup `/h-design` trước?** Có, một vòng nhẹ (1 trang HTML artifact, 4 khung) trước khi cook P3. Lý do: (a) user nói "vẫn khó xài" sau nhiều vòng sửa chữ ở màn hình; cái mới là *hình ảnh* (ảnh cắt trong bảng 6 cột và bộ chọn phần tử), không phải copy, nên đánh giá bằng mắt rẻ hơn viết code rồi sửa; (b) layout ảnh ở 390px và chiều cao hàng stacked là rủi ro thật; (c) mockup cho user thấy ngay "người duyệt chỉ nhìn dòng không chắc". Mockup 4 khung: bảng duyệt desktop với ảnh, cùng bảng ở 390px, bảng sửa dòng với picker, hộp lập kế hoạch 1 ô + các trạng thái quét (đang quét, hỏng, không cho phép). Không cần mockup cho API/request (dùng control có sẵn).

| Phase | Mục tiêu | File sở hữu | Phụ thuộc BE | QA |
|---|---|---|---|---|
| **D0** Mockup (`/h-design`) | chốt bố cục ảnh cắt, picker, trạng thái quét | artifact, không code | không | user duyệt |
| **D1** Kiểu + model + mock | `ScanElement/ScanRequest/ScanStatus`, `TargetRef.element_id`, `ResolveEntry.element_id/crop`, `checklist-scan-model.ts`, mở rộng `AttentionKind`, `checkKindSpec` kind mới, dựng mock scan + ảnh PNG, `checklist-api.ts` (`getScan`, `getScanRequests`, `cropUrl`) | `checklist-types.ts`, `checklist-api.ts`, `checklist-scan-model.ts` (+test), `checklist-review-model.ts` (phần attention/planGap), `fixtures/checklist-api-mock.ts` | chỉ cần **hình dạng** (contract.md + `fe-developer.md` mục 4 chốt), không cần BE chạy | không (unit test) |
| **D2** Lập kế hoạch + trạng thái quét | hộp 1 ô, upload-dialog, dòng quét 6 trạng thái, thẻ (`guideFor`) cho state mới, bỏ D3 tick/storage, (tuỳ ASK_PM 1) journey | `plan-dialog.tsx`, `upload-dialog.tsx`, `[id]/page.tsx`, `checklist-words.ts`, `checklist-storage.ts`, `journey.tsx`, `next-step-card.tsx`(không), specs `:81,:104-190,:574-660,:845-950` | `AnalysisStatus.scan` + state đi thẳng `resolved` cho dòng gắn | có (spec) |
| **D3** Ảnh cắt + picker | cột ảnh trong bảng, `Found` block, picker + hand-fallback, attention mới, responsive 390 | `review-table.tsx`, `row-sheet.tsx`, `screenshot-dialog.tsx`/`element-crop.tsx`, `element-picker.tsx`, `plan-tab.tsx`, `plan-overview.tsx` | route `crop` + `/scan` + `target.element_id` + `row.resolve` điền sẵn | **có, kèm xem trình duyệt 1280/390** |
| **D4** Phần API | picker request + field JSON, kind mới trong `checkKindSpec`, hiển thị `request`/trường | `row-sheet.tsx` (`Setting`), `checklist-words.ts`, `checklist-review-model.ts` | `/scan/requests`, `PARAM_RULES` mới | có |
| **D5** Hợp nhất + hồi quy | approve dialog (độ tươi, dòng "trang đổi"), kết quả `target_unresolved`, legacy test (AC 8), dọn spec, cập nhật graph, đo trên `437f7a10` (AC 11) | specs, `approve-dialog.tsx`, words | toàn bộ BE xong + checklist `437f7a10` | có, kèm QA kiểm bố cục (AC 5) |

Ghi chú xếp: D1 làm song song BE từ ngày đầu. D2 và D3 có thể làm trên mock trước khi BE xong (như vòng trước), D5 cần BE thật.

### Rủi ro
1. **Giữ nguyên `row.resolve` (mục 2/4.5)** là giả định lớn: nếu BE không điền, mọi hàm resolve (`approvalSummary`, tag, attention, ma trận) phải viết lại; ước tính tăng ~2 phase.
2. **Vòng sửa-lưu-tìm lại biến mất chỉ khi BE giữ state `resolved` sau khi đổi sang phần tử khác trong bản đồ** (ASK_PM 3); nếu không, nỗi đau 2 ở mục 1 còn nguyên.
3. **Người duyệt thứ hai bị khoá sửa** (`planLock`, `editOffReason` `review-model.ts:838-848,909-915`): trong state `resolved` người duyệt xem ảnh cắt nhưng sửa là thành tác giả (D16). Nếu D16 bật thì "chỉ phải xem dòng không chắc" cho ai? Tác giả xem trước khi chuyển, người duyệt xem lại. Cần PM chốt.
4. **Riêng tư:** ảnh cắt từ trang thật (mongchiton.vn production) có thể chứa dữ liệu cá nhân (tên người trong banner, giỏ hàng). Retention, tenant isolation, và quyền route crop cần đặt như artifact chạy. Không phải việc FE nhưng ảnh hưởng thiết kế.
5. **Kích cỡ:** ~100-500 ảnh mỗi checklist; lazy-load + lọc mặc định "Needs a look" ở bảng; mock nên có 150 dòng để bắt vỡ layout.
6. **Độ mới:** trang đổi sau quét. Cần hiển thị "scanned at" và nút quét lại (`Plan again` đã có; ASK_PM 4).
7. **Spec lớn:** `checklist-dashboard.spec.ts` 1739 dòng sẽ khó sửa an toàn một lần; nên chia theo phase (D2 sửa nhóm plan/D3, D3 nhóm bảng/sheet).
8. **Bộ nhớ máy:** mỗi lúc một việc nặng (build, Playwright); mock cần PNG nhỏ (< 5 KB mỗi cái) để spec không chậm.

---

## ASK_PM (nghiệp vụ còn treo)

- question: 1. Có gộp "Review" và "Approve" thành một bước (hành trình 5 bước) khi checklist toàn dòng đã gắn? Hiện state `analyzed` (bước 3) bị bỏ qua, hành trình nhảy từ 2 sang 4.
  context: `journey()` `review-model.ts:51`; `stateWords` `checklist-words.ts:334-342`
  blocked_on: D2 (hành trình, thẻ)
- question: 2. Bỏ hẳn ô "tự tìm phần tử sau khi lập kế hoạch" và dấu `sessionStorage` (D3)? Đề xuất: bỏ; nút "Find the other N elements" chỉ hiện khi còn dòng chưa gắn hoặc checklist cũ.
  context: `checklist-storage.ts`, `page.tsx:216-251`, ~10 test D3
  blocked_on: D2
- question: 3. Khi người duyệt chọn phần tử khác từ bản đồ cho một dòng đã gắn, state có ở lại `resolved` (không phải tìm lại) không? Quyết định này của BE/PM làm biến mất vòng sửa-lưu-tìm lại.
  context: `page.tsx:405-412`, `saveConsequence`
  blocked_on: D3 (hành vi lưu), AC 4
- question: 4. Một cờ `read_page` hay hai (quét và đọc)? Contract nói tắt được "theo từng yêu cầu"; FE cần một ô hay hai. Và có nút "Scan again" riêng (quét lại không lập kế hoạch lại) không?
  context: `checklist-api.ts:15`, `pageReadWords`
  blocked_on: D2
- question: 5. Phần tử chỉ có ở một khung (ví dụ menu burger chỉ ở mobile) là "fix" (chặn duyệt) hay "look"? Kind `desktopOnly` đã miễn mobile.
  context: `attentionItems` level, `approvalSummary`
  blocked_on: D3
- question: 6. Ảnh cắt do ai xem: tác giả (trước khi chuyển) hay người duyệt thứ hai (state `resolved`, dòng khoá)? Với D16 bật người duyệt không thể sửa mà không thành tác giả.
  context: `planLock`/`editOffReason`
  blocked_on: D3 (khoá hàng/hiển thị picker ở chế độ chỉ xem)

GRAPH_UPDATE
- graph đã cập nhật: không cần — khảo sát chỉ đọc, không thêm/xoá file, không đổi import. Khi cook: `checklist-dashboard` thêm `element-crop.tsx` (nếu tạo), `element-picker.tsx`, `checklist-scan-model.ts`, `checklist-scan.test.ts`, spec scan mới.
- file mới đã đưa vào graph: không có
- hgraph check --changed: không chạy (không có thay đổi; chỉ ghi report + log trong `plan/20261223-2140-checklist-scan-first/reports/survey/`)
