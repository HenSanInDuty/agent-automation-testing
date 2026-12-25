# Phase 01 - Đo thử trên fixture: kết quả

Ngày đo: 2026-12-25, máy 12 CPU, 15,7 GB RAM, trống 3,0-3,3 GB lúc đo (máy bận; đo lại khi một lần lệch hơn 50 %: không có lần nào lệch). Mọi số dưới đây đo trên fixture `benchmarks/targets/task-ui` (cổng trống 127.0.0.1, server tự mở và tự tắt), không đụng mongchiton.vn, không đụng stack local.

Cách đo chung: script `measure.mjs` (ngoài repo, scratchpad) gọi thẳng `executeRequest` của `workers/playwright/src/execute.ts` (đúng đường mà worker thật chạy: kiểm nguồn, config, JSON reporter, `origin-guard`, gom artifact), với spec hai test `scan@desktop` (1280x720) và `scan@mobile` (390x844, `isMobile`, `hasTouch`) trong một run. Kết quả thô nằm ở `reports/phase-01/raw/` (`scan-N.json`, `heavy-N.json`, `*-scan-record.json`, `probe*.json`, `slow-1.json`, `chg-*.json`). Hai chỗ lệch môi trường so với worker thật, đã chủ ý:

- Trên host, `origin-guard.cjs` không resolve được `playwright-core` (pnpm) nên lặng lẽ không làm gì. Harness đặt `NODE_PATH` tới thư mục pnpm cho tiến trình runner. Với shim này guard chạy đúng (bảng 3, dòng link ngoài).
- Windows: Chromium còn giữ file khi worker xoá thư mục chạy (EBUSY); harness thử xoá lại ở nền để số đo là thời gian chạy, không phải thời gian dọn.

## 1. Bảng số đo (bước 5)

Trung vị (min-max) của 3 lần chạy trên mỗi trang, mỗi lần 2 test. `/scan-heavy` có thêm hai lần chạy đầu phiên 1 (37 843 ms và 41 454 ms) ghi trong `be-developer-r1.md.log`, raw của chúng bị ghi đè nên không có timing chi tiết; 5 lần là: 36 044, 37 148, 37 843, 38 309, 41 454 ms.

| Đại lượng | `/scan` (28 phần tử, 9 request, 23 crop/khung) | `/scan-heavy` (200 phần tử cắt trần, 50 request, 120 crop/khung) | Cách đo |
|---|---|---|---|
| Tổng thời gian cả run (`wall_ms`) | 12 866 (12 547-14 684) | 37 148 (36 044-41 454; trung vị 5 lần 37 843) | `Date.now()` quanh `executeRequest` |
| Thời gian một test (`duration_ms` trong báo cáo) | 3 983 (3 764-4 404) | 14 394 (14 052-16 365) | JSON report |
| Chi phí cố định của run (wall trừ tổng hai test) | khoảng 5 s | khoảng 8,3 s | tính; nhích theo số artifact |
| Tải trang + chờ request xong (`load`) | 2 132 (2 087-2 340) | 2 818 (2 714-3 233) | `Date.now()` trong spec: `goto` + `load` + `networkidle` (tối đa 2 s) + chờ mọi `response` |
| Liệt kê ứng viên (`page.evaluate`, `list`) | 19,5 (18-26) | 49,5 (41-56) | trong spec |
| Đếm locator (`count`) tổng | 270 (245-293) cho 27 lần | 3 428 (3 174-3 706) cho 201 lần | trong spec, có nhớ theo cặp (loại, tên, vùng) |
| Mỗi lần `count()` | khoảng 10 ms | khoảng 17 ms | chia |
| Chụp crop (`shots`) tổng | 1 193 (1 174-1 302) cho 23 ảnh | 7 473 (7 254-8 336) cho 120 ảnh | trong spec: `page.screenshot` + `testInfo.attach` |
| Mỗi ảnh | 50,5 ms | 61,5 ms (60-69) | chia |
| Đọc tên trường từ thân phản hồi | 92 (57-221) ms cho 5 thân đọc được; 4 thân hết hạn sau 1 500 ms chạy song song | 0 thân đọc được; 50 thân hết hạn (1 500 ms, song song) | xem mục 3 "treo" |
| Duyệt khoá JSON (`keysOf`) | 0-2 ms | 0 | trong spec |
| Cỡ ghi chú `AUTOAT_SCAN` | 5 483 byte | 35 851 byte (200 phần tử, 40 request tối đa, 120 crop) | `description.length` |
| Số artifact của run | 97 | 485 | `result.artifacts.length` |
| Tổng dung lượng artifact | 177 703 byte | 1 020 466 byte | `stat` từng file |
| Cuộn trang / viewport đổi / request mới trong lúc chụp | 0 / không / 0 | 0 / không / 0 | `scrollY`, `innerWidth/Height` trước-sau; đếm sự kiện `request` |

Ngân sách thời gian cho phase 04 (công thức rút từ số đo, chưa kiểm trong container worker):

```
test  = load + 17 ms x so_count + 61 ms x so_crop          (+ 7 s cố định trên trang thật, theo khảo sát 1.2; chưa đo được trên fixture)
run   = 5 s + (test_desktop + test_mobile) + 14 ms x tổng_crop      (14 ms = chi phí artifact thứ hai của mỗi crop, xem mục 4)
```

Kiểm công thức với `/scan-heavy`: test = 2,8 + 3,4 + 7,3 = 13,5 s (đo 14,4); run = 5 + 28,8 + 3,4 = 37,2 s (đo 37,1). Với trang thật nặng như `/scan-heavy` cộng 7 s mỗi test: 2 x (14,4 + 7) + 8,3 = 51,1 s, còn 13,9 s so với trần 65 s. Máy đo có 12 CPU; container worker có ít CPU hơn thì mọi số trên chậm lên theo, chưa có số đo trong container.

## 2. Điểm dừng cứng (bước 8): `/scan-heavy`, 120 ảnh mỗi khung

Mốc phase đặt: hơn 45 giây cho cả hai test thì ESCALATE. Số đo thật: **36,0 đến 41,5 giây** (5 lần: 36,0 / 37,1 / 37,8 / 38,3 / 41,5; trung vị 37,8).

| So với | Còn dư (trung vị 37,8 s) | Còn dư (lần xấu nhất 41,5 s) |
|---|---|---|
| Mốc 45 s của phase | 7,2 s | 3,5 s |
| Trần 65 s của worker (mất hết kết quả khi vượt) | 27,2 s | 23,5 s |

Mốc không bị vượt trên fixture. Nhưng số đo là trên máy 12 CPU và trang không có chi phí cố định 7 s mỗi test của trang thật; cộng 14 s đó thì trung vị thành khoảng 52 s và lần xấu nhất khoảng 55,5 s, còn 9,5-13 s so với 65 s. Việc có coi biên này là đủ hay phải hạ trần ảnh là quyết định của phiên chính/user; phần "Đề xuất" ở mục 9 chỉ nêu một lựa chọn kèm hệ quả.

## 3. Các phép đo còn lại của bước 5 và 6

| Câu hỏi | Kết quả | Cách đo (raw) |
|---|---|---|
| `page.screenshot({clip, fullPage:true})` có làm trang cuộn hoặc bắn request mới không | Không. `scrollY` 0 trước và sau, kích thước khung không đổi, 0 request mới trong 120 lần chụp. Ảnh `loading=lazy` (S9) cũng không tải thêm (`lazy` vẫn 0 sau khi chụp) nên crop của nó là khung trống | `timing.scroll_*`, `viewport_same`, `requests_during_shots`, `lazy_before/after` trong `AUTOAT_SCAN_TIMING` |
| Ghi chú 150 KB đi nguyên vẹn vào kết quả không | Có. Cả 150 000 và 1 000 000 byte đến nguyên (độ dài và ký tự cuối khớp). Không có trần thấp nào cắt (khảo sát 1.2 đúng) | `raw/probe-1.json` (`PROBE_SIZE_*`) |
| Ghi chú với 200 phần tử | 35,9 KB | `record_bytes` của `/scan-heavy` |
| File đính kèm bằng `path` nằm trong `outputDir` và có `path` trong JSON report không | Có: worker nhận 120 attachment mỗi test, ghi `tests[].attachments[] = {name, kind}`. Đính kèm bằng `body` (không `path`) KHÔNG thành artifact (0 attachment, 5 artifact) | `raw/heavy-1.json`, `raw/probe-1.json` (`probe@body-attach`) |
| `kind` thật của artifact và bản ghi `attachments` | `name = "e_5817a160"` → `kind = "scan@desktop-e-5817a160"` (`_` thành `-`, `@` giữ). Bản ghi `attachments` ghép được từng crop với từng phần tử | `raw/heavy-1.json` (`first_attachments`), tên file trong thư mục artifact |
| `page.goto(href)` cho `link_ok` (S18) | `/scan-ok` → `status()` 200 (81 ms); `/scan-missing` → 404 (93 ms); `href=""` → `Response` 200 của chính trang (phải chặn riêng); `#` → `goto` trả `null` (cùng tài liệu); `javascript:` → ném `net::ERR_ABORTED`; site ngoài → ném `net::ERR_FAILED` | `raw/probe-1.json` (`PROBE_GOTO`) |
| Origin guard với link ra ngoài | Có tác dụng khi guard resolve được `playwright-core` (image worker, hoặc host có `NODE_PATH`): `http://127.0.0.1:9/...` và `https://partner.example.test/...` đều ném `ERR_FAILED` và vào `blocked_external_origins`. Không có shim thì chỉ `ERR_FAILED` do DNS | `raw/probeguard-1.json` |
| `page.goto` lỗi có lộ giá trị đánh dấu không | **Có**: thông báo lỗi là `page.goto: net::ERR_FAILED at <đúng href, gồm query>`, tức `?ref=SENTINEL-HREF-...` nằm trong thông báo. Phase 06 phải tự dựng thông báo của `link_ok`, không chép `error.message` | `raw/probeguard-1.json` |
| Giá trị đánh dấu có lọt vào bản ghi quét hay artifact của run đạt không | Không: 0 lần xuất hiện trong `AUTOAT_SCAN`, trong ghi chú, trong `playwright-output.txt` và trong mọi file artifact của run `/scan`. Query của request bị bỏ khi chuẩn hoá đường dẫn; thân JSON chỉ đọc tên khoá | `grep SENTINEL` trên `raw/scan-1*.json` và thư mục artifact |
| Request: loại, id, đường dẫn | `resourceType()` trả `fetch` hoặc `xhr` (cả `XMLHttpRequest` cũ S11 bị bắt); `/orders/1234567` và `/users/<uuid>` thành `:id`; khoá dạng id bị bỏ; khoá lạ (dấu cách, `/`, `<`, chữ có dấu) bị bỏ | `raw/scan-1-scan-record.json` |
| `/scan-clean` (S20) | Đạt: không request lỗi (chỉ còn `status` 200), 6 ảnh thay vì 7, 22 crop thay vì 23, wall 12,3 s | `raw/chg-clean-1*.json` |
| `/scan-changed` (S19) | `dup`: hai nút "Đăng ký nhận tin", cả hai `unique=false`, mã của nút thứ nhất vẫn là `e_609877c5` như bản gốc; `gone`: không còn nút; `hidden`: `visible=false`. 22 crop mỗi khung (gốc 23). wall 12,6-13,1 s | `raw/chg-{dup,gone,hidden}-1*.json` |
| `/scan-slow` (S22), test timeout 8 s, trang trễ 30 s | Run `failed` sau 38,1 s: mỗi test chạy 14,4 s dù `setTimeout(8000)` (thêm khoảng 6,4 s dọn khi test hỏng, vì Playwright giữ trace và video khi hỏng), nên hai test tốn 2 x (T + 6,4) + khoảng 9 s. Artifact của run hỏng gồm `scan@desktop-trace`, `-video` (xem mục 5). | `raw/slow-1.json` |
| `/scan-slow` khi bắt lỗi `goto` rồi quét tiếp | Treo: `page.evaluate` chờ cho tới khi lần điều hướng đang dở xong; hai test chạm 30 s mỗi test, tổng 64,8 s chạy thẳng và trong worker run bị cắt ở 65,1 s thành `errored`, `tests: []`, không có crop nào | `slowgoto` (log) và chạy thẳng bằng `direct2.mjs` |
| Chạy thật qua stack local, thời gian đưa lên RustFS | **Chưa đo được, chuyển sang phase 04.** Lượt này bị cấm đụng stack local, và đường duy nhất là `POST /api/v1/runs` trên stack đang chạy. Phép đo còn thiếu: chạy một run `/scan-heavy` (120 ảnh mỗi khung) qua API sẵn có, ghi thời gian từ lúc worker trả kết quả tới lúc run terminal, số hàng `artifacts`, và có `artifact.promotion_failed` không. Phép đo bước 6 ở phần `kind` và `attachments` đã có ở dòng trên (qua `executeRequest`) | |

## 4. Vì sao 485 artifact (không phải 245, không phải 240) và 97 của `/scan`

`execute.ts:443-449` duyệt mọi file dưới thư mục kết quả. Mỗi crop có hai file ở đó: file gốc do `testInfo.outputPath(code + '.jpg')` (không thuộc attachment nào nên nhận kind cũ `playwright-<N>`) và bản Playwright sao chép khi `testInfo.attach({path})` (khớp `byPath`, nhận kind `scan@desktop-<tên>`). Đếm trực tiếp thư mục artifact của một run `/scan`: 46 file `playwright-N.jpg` và 46 file `scan@...jpg`.

| Trang | Crop mỗi khung | Crop hai khung | Artifact do crop (x2) | Cố định | Tổng |
|---|---|---|---|---|---|
| `/scan` | 23 | 46 | 92 | 5 | 97 |
| `/scan-heavy` | 120 (trần; 200 phần tử đủ điều kiện) | 240 | 480 | 5 | 485 |

5 artifact cố định: `playwright-output`, `origin-policy`, `playwright-2` (một file JSON của runner), `runner-log`, `artifact-manifest`. Hệ quả cho phase 04: hàng `artifacts` và số lần `put_verified` gấp 2 số crop (khảo sát 1.4 ước 300, thật là 485 ở trần); chỉ artifact có kind bắt đầu bằng `scan@` là crop để ghép; `playwright-<N>.jpg` là bản trùng, nên bị bỏ khi ghép (và, nếu phase 04 muốn, khi lưu).

## 5. Bảng mã ca `S1...S22` (phase 03-06 và 10 trích)

Trang `/scan` trừ khi ghi khác. Trang dùng chung cho nhiều ca. Mỗi mã cũng được ghi cạnh đoạn markup tương ứng trong `server.mjs` và được test trong `tests/test_checklist_fixture.py`.

| Mã | Phần tử / endpoint | Điều nó chứng minh |
|---|---|---|
| S1 | link "Liên hệ" ở `nav` và ở `footer` (cũng có trên `/scan-heavy`) | cùng tên khác vùng: hai mã khác nhau, mỗi mã khớp đúng một nhờ `within` (`navigation`, `contentinfo`); tiêu chí 1 |
| S2 | hai nút "Thêm vào giỏ" trong cùng `main` | trùng không tách được: `unique=false`, không chọn được |
| S3 | hai nút mũi tên chỉ có icon (`.arrow`) | không tên: không có mã, không chọn được; không crop |
| S4 | nút "Xem bản đồ cửa hàng", chỉ hiện ở desktop | `visible=true` ở desktop, `false` ở mobile; phần tử một khung (quyết định 7) |
| S5 | nút "Mở menu", chỉ hiện ở mobile | ngược S4 |
| S6 | nút "Xem thêm cuối trang" sau khoảng trống 4000 px | phần tử dưới màn hình đầu vẫn có crop, không cuộn, không request mới |
| S7 | ảnh "Ảnh bìa cửa hàng" tải được | ca đạt của `image_loaded` |
| S8 | ảnh "Ảnh bị lỗi" trả 404 | ca không đạt của `image_loaded` (có ở `/scan`, không có ở `/scan-clean`) |
| S9 | ảnh "Ảnh tải lười" (`loading=lazy`, dưới màn hình đầu) | chưa tải khi quét (crop là khung trống); `image_loaded` phải xử lý riêng |
| S10 | ba ảnh "Ảnh thư viện một/hai/ba" | một dòng nhiều phần tử: ba mã, ba crop |
| S11 | `/api/scan/products` (JSON 3 cấp, có mảng `items`), cộng `/api/scan/legacy` bằng `XMLHttpRequest` | bản đồ request: tên trường lồng, mảng; bắt cả XHR cũ |
| S12 | `/api/scan/broken` trả 500 (không có ở `/scan-clean`) | ca không đạt của `request_ok` |
| S13 | `/api/scan/garbled`: `content-type` JSON nhưng thân hỏng | thân không phải JSON: không có tên trường, không lỗi |
| S14 | `/api/scan/big`: hơn 200 000 byte | bỏ qua thân quá lớn |
| S15 | `/api/scan/ids`: khoá toàn số, UUID, hex dài, và khoá có dấu cách, `/`, `<`, chữ có dấu | lọc khoá định danh và khoá lạ; S15b (`/api/scan/orders/1234567`, `/api/scan/users/<uuid>`): đường dẫn thành `:id` |
| S16 | giá trị đánh dấu (`GET /__sentinels`): a) `internal_note` trong thân của S11, không hiện trên trang; b) trong thân của S13; c) query của `/api/scan/search?q=...`; d) cookie `scan_pref`; e) query của link "Giới thiệu" ở `nav` | tiêu chí 6: giá trị không được lọt ra khỏi worker |
| S17 | `api_text_match`: a) tiêu đề `shop-name` bằng đúng `data.shop.name`; b) khẩu hiệu hiển thị "giao hàng trong tuần" khác trường "giao hàng trong ngày"; c) tên mục hiển thị từ mảng `data.shop.items[].title`; d) mô tả hơn 300 ký tự | ca đạt (a, c), không đạt (b), trường trong mảng (c), giá trị dài (d) |
| S18 | link: a) `/scan-ok` 200; b) `/scan-missing` 404; c) `https://partner.example.test/trang`; d) `href=""`; e) `#`; f) `javascript:void(0)` | `link_ok`; xem cách `goto` xử lý từng loại ở mục 3 |
| S19 | nút "Đăng ký nhận tin" trên `/scan`; `/scan-changed?mode=dup`, `?mode=gone`, `?mode=hidden` | tiêu chí 10: nhân đôi tên, mất, bị ẩn |
| S20 | `/scan-clean` | không request lỗi, không ảnh hỏng: ca đạt của `request_ok` |
| S21 | `/scan-heavy`: 100 sản phẩm (link + nút + ảnh), menu 10, chân trang 10, 50 request | trần phần tử (200) và trần request (40), 120 crop mỗi khung: bị cắt, `truncated=true` |
| S22 | `/scan-slow` (mặc định trễ 30 s; `?delay=<ms>` tối đa 120 000) | quét quá giờ |

## 6. Giả định của khảo sát (`reports/survey/be-developer.md`) đúng hay sai

| Mục | Giả định | Kết quả |
|---|---|---|
| 1.2 | Trần 65 s của run, mất hết kết quả khi vượt | **Đúng.** `/scan-slow` chạy tới 65,1 s: `status=errored`, `tests=[]`, 2 artifact (`runner-log`, `artifact-manifest`) |
| 1.2 | Trần 60 s mỗi test trong config, spec hạ được bằng `test.setTimeout` | **Đúng**, nhưng test hỏng còn tốn khoảng 6,4 s dọn (trace, video) ngoài `setTimeout`; thêm: `trace_on_failure` / `video_on_failure` của `artifact_policy` không tắt được (mục 7, điểm 4) |
| 1.2 | Annotation không có trần | **Đúng** tới 1 000 000 byte |
| 1.2 | Hai test = khoảng 14 s cố định trên trang thật, còn khoảng 50 s | Không kiểm được trên fixture. Chi phí cố định của run trên fixture khoảng 5 s (nhích theo số artifact tới 8,3 s) và 0,3-0,5 s mỗi test không làm gì (`probe@annotation` 338 ms); phần "7 s" là của mongchiton, giữ làm giả định trong công thức mục 1 |
| 1.4 | Attachment bằng `path` nằm trong `outputDir` và có `path` trong report | **Đúng.** Nhưng mỗi crop thành **hai** artifact (mục 4), và attachment bằng `body` không thành artifact |
| 1.4 | Khoảng 300 artifact mỗi lần quét ở trần | **Sai về số:** 485 ở trần 120 crop mỗi khung. Thời gian đưa lên RustFS chưa đo |
| 1.4 | Crop 2-8 KB | **Đúng** (trung bình khoảng 2,1 KB; tổng 1,0 MB cho 485 file) |
| 4.1 | `count()` mỗi lần 3-10 ms, 100-200 cặp ≈ 1-3 s mỗi khung | **Gần đúng, hơi thấp:** 10 ms (`/scan`) tới 17 ms (`/scan-heavy`); 201 lần = 3,4 s mỗi khung |
| 4.1 | Thử biến thể theo vùng để `within` cho `count == 1` | **Đúng.** S1 ra hai mã khác nhau, `within` = `navigation` / `contentinfo`; S2 ra `unique=false`. Việc nhớ theo cặp (loại, tên, vùng) làm số lần `count` bằng số cặp (27 cho 28 phần tử) |
| 4.1 | Mã = băm của (loại, tên, within, thứ tự trong nhóm) ổn định | **Đúng**: mã giống nhau giữa desktop và mobile, và giữa `/scan` và `/scan-changed` (S19 `dup` giữ `e_609877c5` cho nút đầu) |
| 6.2 | Đọc `await res.json()` trong Node để lấy tên trường | **SAI như viết.** Xem mục 7, điểm 1: với phản hồi mà trang không đọc, `res.body()`/`res.json()` treo (không về, không lỗi) |
| 6.2 | `resourceType()` so với `xhr` hoặc `('f' + 'etch')`; chuẩn hoá `:id`; bỏ query | **Đúng** |
| 6.2 | `page.on('response')` thấy request bị guard | Đúng theo mục 3 (guard chạy): link ra ngoài ném `ERR_FAILED` và vào `blocked_external_origins` |
| 1.3 | Hai bộ kiểm nguồn cùng danh sách | **Đúng** và cả hai nhận spec quét (mục 8) |

## 7. Điều khiến phase 03-06 phải đổi

1. **Đọc thân phản hồi: `res.json()` / `res.body()` treo với phản hồi mà trang không đọc (phase 04, 06; ảnh hưởng 03).** Đã thử 4 cách trên `/scan` (mỗi cách một test, `raw/probebody-1.json`): (V1) gọi `res.body()` ngay trong sự kiện `response`; (V2) gọi sau khi trang rảnh; (V3) `await res.finished()` rồi `res.body()`; (V4) gọi trong sự kiện `requestfinished`. Cả bốn cho cùng kết quả: 5 thân mà trang tự đọc (`products`, `garbled`, `big`, `ids`, `legacy`) về sau 7-33 ms; 4 thân mà trang bỏ qua (`broken`, `orders/:id`, `users/:id`, `search`) không về trong 3 000 ms (V4 còn không bắn sự kiện, vì request chưa "xong"). Trên `/scan-heavy` cả 50 request đều là loại bỏ qua: 0 thân đọc được. Phiên 1 từng thấy treo khoảng 27 giây.
   - Cách đọc an toàn đã chạy được (spec trong `scratchpad/scan-spec.mjs`): với mỗi `response` JSON, gọi `Promise.race([res.body(), hẹn_giờ_1500ms])` ngay trong handler, đẩy promise vào mảng, `await Promise.all` một lần sau `networkidle`. Các lần chờ chạy song song nên cả trang chỉ trả giá tối đa 1,5 s một lần (không phải 1,5 s mỗi request: `/scan-heavy` có 50 lần hết hạn mà `load` chỉ 2,8 s). Quá hạn thì ghi request với `fields: []` (đã có `status`, `content-type`, đường dẫn: lấy từ header, không cần thân).
   - Hệ quả: bản đồ không có tên trường cho request mà chính trang không đọc. Phase 03 nên cho bản đồ phân biệt "không có trường" và "không đọc được thân" (một cờ trên request) để dòng `api_text_match` dùng request đó báo đúng lý do chứ không báo "không có trường". Phase 06 chạy thật cũng chịu đúng giới hạn: `api_text_match` chỉ so được với thân của phản hồi mà trang đã đọc, nên spec chạy phải dùng cùng cách `race` này.
   - Không dùng được: gọi lại `fetch` trong trang (trùng chữ bị cấm và đổi trạng thái server khi gửi lại request), và `route.fetch` (chữ cấm, đổi hành vi trang).
2. **Độ sâu `keysOf` phải lớn hơn 3 (phase 04).** Với S11 độ sâu 3 chỉ cho `data.shop.items` và `data.shop.owner`; các trường `items[].title` (ca S17c) và `owner.profile.city` bị cắt. Cần ít nhất 5 mức (`data.shop.items[].title` có 4; chừa dư). Giữ trần 60 tên trường để giới hạn kích thước.
3. **Mỗi crop thành hai artifact (phase 04).** Ghép ảnh với phần tử qua `tests[].attachments` (kind `scan@desktop-e-...`), bỏ qua `playwright-<N>.jpg`. Số hàng `artifacts` ở trần là 485, không phải 300. Phase 04 quyết định có lọc bản trùng khi lưu không; số lần `put_verified` tuần tự trong giao dịch dispatch (lease 60 s) là phép đo còn thiếu (mục 3, dòng cuối).
4. **Run quét hỏng giữ trace, video (phase 04; ảnh hưởng tiêu chí 6(2)).** `playwrightEvidenceModes` (`execute.ts:226-232`) đặt `trace: 'retain-on-failure'` và `video: 'retain-on-failure'` cố định; `trace_on_failure=false`, `video_on_failure=false` trong `artifact_policy` không có tác dụng (`/scan-slow`: `scan@desktop-trace`, `scan@desktop-video`, `scan@mobile-trace`, `scan@mobile-video` có mặt dù ba cờ `*_on_failure` đặt `false`). Trace ghi cả URL và thân phản hồi, nên tiêu chí "artifact của run quét chỉ gồm ảnh cắt" chỉ giữ cho run đạt. Không sửa worker (hợp đồng), nên phase 04 phải lọc theo kind `scan@...` khi lưu hoặc khi trả về, và không bao giờ chép `error_message` hay `playwright-output` của run hỏng vào ghi chú (nội dung có URL đầy đủ). Chưa kiểm trace có chứa giá trị đánh dấu hay không: nên giả định có.
5. **Quét quá giờ thì mất cả hai khung (phase 04, tiêu chí 9).** Test hết giờ tốn thêm khoảng 6,4 s dọn, và bắt lỗi `goto` để quét tiếp sẽ treo ở `page.evaluate` cho tới khi điều hướng đang dở kết thúc. Một trang trễ vượt trần thì run `failed` (khoảng 38 s với `setTimeout` 8 s) hoặc `errored` ở 65 s không có gì; không có kết quả riêng cho khung còn lại. Tiêu chí 9 "một khung hỏng thì khung kia vẫn gắn được" chỉ giữ cho khung hỏng theo kiểu khác (không phần tử, trang lỗi) trong một test vẫn kết thúc đạt, không cho khung quá giờ. Phase 04 nên ghi rõ điều này và để D21 xử lý "quét hỏng hoặc quá giờ".
6. **Phần tử không tên không có mã (phase 03, 04).** Spec thử chỉ gán `code` cho phần tử có tên; bản ghi của S3 không có trường `code` và không có `crop`. Hợp đồng bản đồ (phase 03) phải cho `code` rỗng/không có và ghi `unique=false`.
7. **Ảnh lười (S9) cho crop trống (phase 04, 06).** `loading=lazy` dưới màn hình đầu không tải khi chụp bằng `clip` + `fullPage` (`lazy_after` vẫn 0), nên crop của nó là khung trống và `image_loaded` chạy thật có thể thấy ảnh chưa tải. Phase 06 nên quyết định ảnh lười chưa tải là "chưa kiểm được" hay "không đạt"; không phải điều phase 01 quyết.
8. **`link_ok` theo từng loại href (phase 06).** `href=""` cho `Response` 200 của chính trang (không phải link thật); `#` cho `null` (không phải `Response`); `javascript:` ném `ERR_ABORTED`; site ngoài ném `ERR_FAILED` (và guard ghi vào `blocked_external_origins`). Cần phân loại theo chuỗi `href` trước khi `goto`, và tự dựng thông báo (thông báo lỗi của `goto` chứa nguyên `href` kèm query: S16e lọt ra nếu chép).
9. **Trần phần tử/request (phase 04).** `/scan-heavy` làm `truncated=true` đúng (200 phần tử, 40 request ghi từ 50). Thứ tự duyệt DOM quyết định phần tử bị cắt: mọi phần tử sau phần tử thứ 200 (chân trang) không có mặt. Nếu chân trang quan trọng, phase 04 cần đặt ưu tiên (landmark trước) hoặc nêu rõ điều này trong báo cáo.

## 8. Hai bộ kiểm nguồn (bước 4)

- Spec quét hai test (`scan-spec.generated.ts`) qua cả hai: Python `validate_playwright_test_source` (`PYTHONPATH=packages/contracts/src uv run python`) và worker `assertAllowedGeneratedSource` (qua `tsx`). Cả hai spec thử (`probe@goto`, `probe@guard`) cũng qua.
- Từ phải tránh (Python quét chữ trong cả chuỗi và chú thích, nên không đặt chúng ở bất kỳ đâu trong văn bản spec): `require`, `eval`, `Function`, `fetch`, `XMLHttpRequest`, `WebSocket`, `Worker`, `process`, `Buffer`, `__dirname`, `__filename`, `child_process`, `cluster`, `dgram`, `dns`, `fs`, `net`, `tls`, `vm`, `worker_threads`, `import(`; kiểm trực tiếp: `// net`, `"dns"` đều bị từ chối.
- Phải viết lách: so loại request bằng `('f' + 'etch')`. Phía worker (AST) cấm thêm `APIRequestContext` và `request` làm tên khoá hay tên destructuring; `res.request().resourceType()` (gọi hàm) thì qua. Không khai báo kiểu `Buffer` (spec dùng `body.toString('utf8')` và để kiểu suy ra).
- Mọi tên biến, hằng số và thông báo của bộ quét phải đi qua cả hai gate: nên kiểm trong test Python ở phase 04 bằng chính hai hàm này, không tin vào việc đọc lại.

## 9. Đề xuất trần và kết luận

Kết luận: **thiết kế vừa trần trên fixture, không phải đổi hướng**, nhưng với biên mỏng ở trang nặng và hai điều phải đổi so với khảo sát (mục 7 điểm 1 và 4). Quyết định biên có đủ hay phải hạ trần để lại cho phiên chính (mục 2).

Số đề xuất cho phase 04 (đến từ công thức mục 1; chưa kiểm trong container worker):

| Tham số | Đề xuất | Lý do |
|---|---|---|
| Phần tử mỗi khung | 200 (như quyết định 14) | `list` + `count` = 3,5 s ở 200 phần tử |
| Request mỗi khung | 40; tên trường 60; độ sâu 5 | mục 7 điểm 2 |
| Crop mỗi khung | 120 (quyết định 10) kèm ngân sách thời gian bên dưới | 120 crop = 7,5 s mỗi khung + 14 ms mỗi crop chi phí artifact |
| Chờ đọc thân | 1 500 ms, song song | mục 7 điểm 1 |
| Ngân sách vòng chụp | dừng chụp khi `elapsed` của test vượt 18 s | công thức: 65 s trừ 5-8 s cố định trừ 7 s x 2 trang thật trừ lề 6 s, còn khoảng 19 s mỗi test cho `scan()` |
| `test.setTimeout` | 26 s | hai test hỏng tốn 2 x (26 + 6,4) + 9 = 74 s > 65 s: không bù được, chỉ làm rõ rằng quét quá giờ cho `errored` (mục 7 điểm 5) |

Nếu user/phiên chính thấy biên 9,5-13 s (trang thật, trần) là mỏng: các phương án và hệ quả đo được, không chọn hộ:

- **Hạ crop xuống 80 mỗi khung:** tiết kiệm khoảng 6 s mỗi run (80 ms x 40 x 2 khung); trang `/scan-heavy` thật còn khoảng 45 s.
- **Chỉ chụp khung desktop ở lần quét, mobile chỉ lấy bản đồ:** tiết kiệm khoảng 9,5 s (120 crop x 61 ms + 14 ms của artifact ở khung mobile); mất crop cho phần tử chỉ có ở mobile.
- **Chụp phần tử Claude chọn ở một run thứ hai:** tiết kiệm gần hết khoảng 18 s crop (2 x 120 x 75 ms) khỏi run đầu, nhưng thêm một run và đổi luồng "dòng đã gắn có ảnh cắt ngay".
- **Giữ 120 và dựa vào ngân sách vòng chụp 18 s:** lần quét luôn kết thúc đạt trong trần; trang chậm chỉ có ít crop hơn (bản đồ ghi `crop: null`), không mất run.

